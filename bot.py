import logging
import json
from typing import Any

import telegram
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, User, BotCommand
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    CallbackContext,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
    ApplicationBuilder,
    AIORateLimiter
)
from telegram.constants import ParseMode, ChatAction
import asyncio
import traceback
import html
from database import db
from config import config
from datetime import datetime, timezone
import utils
import textract
import os
import chardet


logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

user_semaphores = {}
user_tasks = {}

HELP_MESSAGE = """Commands:
⚪ /retry – Переделать последний ответ
⚪ /new – Начать новый диалог
⚪ /help – Показать комманды
⚪ /cancel – Остановить текущую генерацию
"""

allowed_telegram_usernames = ["@nanzat0", "@Tranqu1111ty"]

def split_text_into_chunks(text, chunk_size):
    for i in range(0, len(text), chunk_size):
        yield text[i:i + chunk_size]


async def is_bot_mentioned(update: Update, context: CallbackContext):
     try:
         message = update.message

         if message.chat.type == "private":
             return True

         if message.text is not None and ("@" + context.bot.username) in message.text:
             return True

         if message.reply_to_message is not None:
             if message.reply_to_message.from_user.id == context.bot.id:
                 return True
     except:
         return True
     else:
         return False
     

async def register_user_if_not_exists(update: Update, context: CallbackContext):
    user = update.effective_user
    chat_id = update.effective_chat.id
    if not db.check_if_user_exists(user.id):
        db.add_new_user(
            user_id=user.id,
            chat_id=chat_id,
            user_name=user.username or "",
            first_name=user.first_name or "",
            last_name=user.last_name or "",
        )
    if user.id not in user_semaphores:
        user_semaphores[user.id] = asyncio.Semaphore(1)        


async def start_handle(update: Update, context: CallbackContext):
    await register_user_if_not_exists(update, context)
    user_id = update.effective_user.id

    reply_text = "Привет! Я чат бот со встроенным ИИ 🤖\n\n"
    reply_text += HELP_MESSAGE

    await update.message.reply_text(reply_text, parse_mode=ParseMode.HTML)


async def help_handle(update: Update, context: CallbackContext):
    await register_user_if_not_exists(update, context)
    user_id = update.effective_user.id
    await update.message.reply_text(HELP_MESSAGE, parse_mode=ParseMode.HTML)


async def unsupport_message_handle(update: Update, context: CallbackContext, message=None):
    error_text = f"Я не знаю как читать файлы, видео или фотографии"
    logger.error(error_text)
    await update.message.reply_text(error_text)
    return


async def is_previous_message_not_answered_yet(update: Update, context: CallbackContext):
    await register_user_if_not_exists(update, context)

    user_id = update.effective_user.id
    if user_semaphores[user_id].locked():
        text = "⏳ Пожалуйста <b>подождите/b> ответа на предыдущее сообщение\n"
        text += "Или можете прервать его /cancel"
        await update.message.reply_text(text, reply_to_message_id=update.message.id, parse_mode=ParseMode.HTML)
        return True
    else:
        return False
    

async def new_dialog_handle(update: Update, context: CallbackContext):
    await register_user_if_not_exists(update, context)
    if await is_previous_message_not_answered_yet(update, context): return

    user_id = update.effective_user.id

    db.clean_messages(user_id)
    await update.message.reply_text("Начинаю новый диалог✅")


async def cancel_handle(update: Update, context: CallbackContext):
    await register_user_if_not_exists(update, context)

    user_id = update.effective_user.id

    if user_id in user_tasks:
        task = user_tasks[user_id]
        task.cancel()
    else:
        await update.message.reply_text("<i>Нечего останавливать...</i>", parse_mode=ParseMode.HTML)


async def edited_message_handle(update: Update, context: CallbackContext):
    if update.edited_message.chat.type == "private":
        text = "🥲 К сожалению, <b>редактирование</b> сообщений не поддерживается"
        await update.edited_message.reply_text(text, parse_mode=ParseMode.HTML)


async def error_handle(update: Update, context: CallbackContext) -> None:
    logger.error(msg="Exception while handling an update:", exc_info=context.error)

    try:
        # collect error message
        tb_list = traceback.format_exception(None, context.error, context.error.__traceback__)
        tb_string = "".join(tb_list)
        update_str = update.to_dict() if isinstance(update, Update) else str(update)
        message = (
            f"An exception was raised while handling an update\n"
            f"<pre>update = {html.escape(json.dumps(update_str, indent=2, ensure_ascii=False))}"
            "</pre>\n\n"
            f"<pre>{html.escape(tb_string)}</pre>"
        )

        # split text into multiple messages due to 4096 character limit
        for message_chunk in split_text_into_chunks(message, 4096):
            try:
                await context.bot.send_message(update.effective_chat.id, message_chunk, parse_mode=ParseMode.HTML)
            except telegram.error.BadRequest:
                # answer has invalid characters, so we send it without parse_mode
                await context.bot.send_message(update.effective_chat.id, message_chunk)
    except:
        await context.bot.send_message(update.effective_chat.id, "Some error in error handler")


async def message_handle(update: Update, context: CallbackContext, message=None):
    # check if bot was mentioned (for group chats)
    if not await is_bot_mentioned(update, context):
        return

    # check if message is edited
    if update.edited_message is not None:
        await edited_message_handle(update, context)
        return
    
    chat_id = update.effective_chat.id
    temp_dir = "/tmp/telegram_bot"
    os.makedirs(temp_dir, exist_ok=True)
    
    _message = ""
    if message:
        _message = message
    elif update.message.text:
        _message = update.message.text
    
    if update.message.photo:
        try:
            photo = await update.message.photo[-1].get_file()
            mime_type = photo.file_path.split('.')[-1].lower() if photo.file_path else None
            if mime_type is None:
                await update.message.reply_text("🥲 Не могу прочитать файл</b>!", parse_mode=ParseMode.HTML)
                return   
            original_path = f"{temp_dir}/{chat_id}_original_{update.message.photo[-1].file_id}.{mime_type}"
            await photo.download_to_drive(original_path)
            raw_text = textract.process(original_path)
            encoding = chardet.detect(raw_text)['encoding']
            _message += "\n" + raw_text.decode(encoding)
        except:
            await update.message.reply_text("🥲 Не могу прочитать файл</b>!", parse_mode=ParseMode.HTML)
            return            
    elif update.message.document:
        try:
            original_path = f"{temp_dir}/{chat_id}_original_{update.message.document.file_name}"
            file = await update.message.document.get_file()
            await file.download_to_drive(original_path)
            raw_text = textract.process(original_path)
            encoding = chardet.detect(raw_text)['encoding']
            _message += "\n" + raw_text.decode(encoding)
        except:
            await update.message.reply_text("🥲 Не могу прочитать файл</b>!", parse_mode=ParseMode.HTML)
            return
    else:
        await update.message.reply_text("🥲 Ваше сообщение пустое</b>!", parse_mode=ParseMode.HTML)
        return        

    # remove bot mention (in group chats)
    if update.message.chat.type != "private":
        _message = _message.replace("@" + context.bot.username, "").strip()

    await register_user_if_not_exists(update, context)
    if await is_previous_message_not_answered_yet(update, context): return

    user_id = update.effective_user.id

    async def message_handle_fn():
        # in case of CancelledError
        n_input_tokens, n_output_tokens = 0, 0

        try:
            # send placeholder message to user
            placeholder_message = await update.message.reply_text("...")

            # send typing action
            await update.message.chat.send_action(action="typing")

            if _message is None or len(_message) == 0:
                 await update.message.reply_text("🥲 Вы прислали <b>пустое сообщение</b>!", parse_mode=ParseMode.HTML)
                 return

            dialog_messages = db.get_messages(user_id=user_id)
            parse_mode = ParseMode.MARKDOWN

            chatgpt_instance = utils.ChatGPT()
            if config.enable_message_streaming:
                gen = chatgpt_instance.send_message_stream(_message, dialog_messages=dialog_messages)
            else:
                answer, (n_input_tokens, n_output_tokens), n_first_dialog_messages_removed = await chatgpt_instance.send_message(
                    _message,
                    dialog_messages=dialog_messages
                )
                async def fake_gen():
                    yield "finished", answer, (n_input_tokens, n_output_tokens), n_first_dialog_messages_removed

                gen = fake_gen()

            prev_answer = ""
            
            async for gen_item in gen:
                status, answer, (n_input_tokens, n_output_tokens), n_first_dialog_messages_removed = gen_item
                logger.info(len(answer) - len(answer[:4096]))
                answer = answer[:4096]  # telegram message limit
                
                    
                # update only when 100 new symbols are ready
                if abs(len(answer) - len(prev_answer)) < 100 and status != "finished":
                    continue
                try:
                    await context.bot.edit_message_text(answer, chat_id=placeholder_message.chat_id, message_id=placeholder_message.message_id, parse_mode=parse_mode)
                except telegram.error.BadRequest as e:
                    if str(e).startswith("Message is not modified"):
                        continue
                    else:
                        await context.bot.edit_message_text(answer, chat_id=placeholder_message.chat_id, message_id=placeholder_message.message_id)

                await asyncio.sleep(0.01)  # wait a bit to avoid flooding
                
                prev_answer = answer
            
            # update user data
            new_dialog_message = {"user": [{"type": "text", "text": _message}], "bot": answer, "date": datetime.now(timezone.utc).isoformat()}

            db.set_messages(
                user_id,
                db.get_messages(user_id) + [new_dialog_message]
            )
            logger.info(db.get_messages(user_id))

        except asyncio.CancelledError:
            # note: intermediate token updates only work when enable_message_streaming=True (config.yml)
            raise

        except Exception as e:
            error_text = f"Что-то пошло не так. Причина: {e}"
            logger.error(error_text)
            logger.error(traceback.format_exc())
            await update.message.reply_text(error_text)
            # traceback.print_exc()
            return

        # send message if some messages were removed from the context
        if n_first_dialog_messages_removed > 0:
            if n_first_dialog_messages_removed == 1:
                text = "✍️ <i>Напоминание:</i> Текущий диалог слишком длинный, поэтому <b>fпервое сообщение</b> было удалено из контекста.\n Отправьте комманду /new для начала нового диалога"
            else:
                text = f"✍️ <i>Напоминание:</i> Текущий диалог слишком длинный, поэтому <b>{n_first_dialog_messages_removed} первых сообщений</b> были удалены из контекста.\n Отправьте комманду /new для начала нового диалога"
            await update.message.reply_text(text, parse_mode=ParseMode.HTML)

    async with user_semaphores[user_id]:
        task = asyncio.create_task(
            message_handle_fn()
        )            

        user_tasks[user_id] = task

        try:
            await task
        except asyncio.CancelledError:
            await update.message.reply_text("✅ Отменено", parse_mode=ParseMode.HTML)
        else:
            pass
        finally:
            if user_id in user_tasks:
                del user_tasks[user_id]


async def retry_handle(update: Update, context: CallbackContext):
    await register_user_if_not_exists(update, context)
    if await is_previous_message_not_answered_yet(update, context): return

    user_id = update.effective_user.id

    dialog_messages = db.get_messages(user_id)
    if len(dialog_messages) == 0:
        await update.message.reply_text("Нет сообщений для перегенерации 🤷‍♂️")
        return

    last_dialog_message = dialog_messages.pop()
    db.set_messages(user_id, dialog_messages)  # last message was removed from the context

    await message_handle(update, context, message=last_dialog_message["user"])


async def post_init(application: Application):
    await application.bot.set_my_commands([
        BotCommand("/new", "Новый диалог"),
        BotCommand("/retry", "Перегенерировать сообщение"),
        BotCommand("/help", "Показать комманды"),
        BotCommand("/cancel", "Прервать текущую генерацию")
    ])

def run_bot() -> None:
    application = (
        ApplicationBuilder()
        .token(config.TOKEN)
        .concurrent_updates(True)
        .rate_limiter(AIORateLimiter(max_retries=5))
        .http_version("1.1")
        .get_updates_http_version("1.1")
        .post_init(post_init)
        .build()
    )

    # add handlers
    user_filter = filters.ALL
    if len(allowed_telegram_usernames) > 0:
        usernames = [x for x in allowed_telegram_usernames if isinstance(x, str)]
        any_ids = [x for x in allowed_telegram_usernames if isinstance(x, int)]
        user_ids = [x for x in any_ids if x > 0]
        group_ids = [x for x in any_ids if x < 0]
        user_filter = filters.User(username=usernames) | filters.User(user_id=user_ids) | filters.Chat(chat_id=group_ids)

    application.add_handler(CommandHandler("start", start_handle, filters=user_filter))
    application.add_handler(CommandHandler("help", help_handle, filters=user_filter))

    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & user_filter, message_handle))
    application.add_handler(MessageHandler(filters.PHOTO & ~filters.COMMAND & user_filter, message_handle))
    application.add_handler(MessageHandler(filters.VIDEO & ~filters.COMMAND & user_filter, unsupport_message_handle))
    application.add_handler(MessageHandler(filters.Document.ALL & ~filters.COMMAND & user_filter, message_handle))
    application.add_handler(CommandHandler("retry", retry_handle, filters=user_filter))
    application.add_handler(CommandHandler("new", new_dialog_handle, filters=user_filter))
    application.add_handler(CommandHandler("cancel", cancel_handle, filters=user_filter))

    application.add_error_handler(error_handle)

    # start the bot
    application.run_polling()



if __name__ == "__main__":
    run_bot()