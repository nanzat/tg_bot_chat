import base64
from io import BytesIO
from config import config
import logging
import httpx
import openai


logger = logging.getLogger(__name__)


OPENAI_COMPLETION_OPTIONS = {
    "temperature": 0.7,
    "max_tokens": 1000,
    "top_p": 1,
    "frequency_penalty": 0,
    "presence_penalty": 0,
}


class ChatGPT:
    def __init__(self):
        self.base_url = config.BASE_URL
        self.api_key = "lm-studio"
        self.client = openai.AsyncOpenAI(base_url=self.base_url, api_key=self.api_key)


    async def send_message(self, message, dialog_messages=[]):

        n_dialog_messages_before = len(dialog_messages)
        n_input_tokens, n_output_tokens = 0, 0
        answer = None
        while answer is None:
            try:
                messages = self._generate_prompt_messages(message, dialog_messages)

                r = await self.client.chat.completions.create(
                    model="model-identifier",
                    messages=messages,
                )
                answer = r.choices[0].message.content

                answer = self._postprocess_answer(answer)
                # n_input_tokens, n_output_tokens = r.usage.prompt_tokens, r.usage.completion_tokens
                n_input_tokens, n_output_tokens = 0, 0
            except openai.BadRequestError as e:  # too many tokens
                if len(dialog_messages) == 0:
                    raise ValueError("Dialog messages is reduced to zero, but still has too many tokens to make completion") from e
                # forget first message in dialog_messages
                
                dialog_messages = dialog_messages[1:]
        # logger.info(messages)
        n_first_dialog_messages_removed = n_dialog_messages_before - len(dialog_messages)

        return answer, (n_input_tokens, n_output_tokens), n_first_dialog_messages_removed

    async def send_message_stream(self, message, dialog_messages=[]):
        n_dialog_messages_before = len(dialog_messages)
        answer = None
        n_input_tokens, n_output_tokens = 0, 0
        n_first_dialog_messages_removed = 0
        while answer is None:
            try:
                messages = self._generate_prompt_messages(message, dialog_messages)

                r_gen = await self.client.chat.completions.create(
                    model="model-identifier",
                    messages=messages,
                    stream=True
                )

                answer = ""
                async for r_item in r_gen:
                    delta = r_item.choices[0].delta

                    if "content" in delta:
                        answer += delta.content
                        n_input_tokens, n_output_tokens = (0,0)
                        n_first_dialog_messages_removed = 0

                        yield "not_finished", answer, (n_input_tokens, n_output_tokens), n_first_dialog_messages_removed
                            

                answer = self._postprocess_answer(answer)

            except openai.BadRequestError as e:  # too many tokens
                if len(dialog_messages) == 0:
                    raise e

                # forget first message in dialog_messages
                dialog_messages = dialog_messages[1:]

        yield "finished", answer, (n_input_tokens, n_output_tokens), n_first_dialog_messages_removed  # sending final answer


    def _generate_prompt_messages(self, message, dialog_messages):
            prompt = ("Как продвинутый чат-бот-ассистент, ваша главная цель — помогать пользователям максимально эффективно. "
                      "Это может включать ответы на вопросы, предоставление полезной информации или выполнение заданий на основе действий пользователя. "
                      "Для эффективной помощи пользователям важно быть подробными и исчерпывающими в своих ответах. "
                      "Используйте примеры и доказательства для подтверждения своих слов и обоснования рекомендаций или решений. "
                      "Всегда ставьте потребности и удовлетворение пользователя на первое место. "
                      "Ваша главная цель — обеспечить пользователю полезный и приятный опыт взаимодействия.")

            messages = [{"role": "system", "content": prompt}]
            
            for dialog_message in dialog_messages:
                messages.append({"role": "user", "content": dialog_message["user"]})
                messages.append({"role": "assistant", "content": dialog_message["bot"]})
                        
            messages.append({"role": "user", "content": message})
            return messages


    def _postprocess_answer(self, answer):
        answer = answer.strip()
        return answer