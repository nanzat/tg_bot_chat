import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    TOKEN = os.getenv('TOKEN') # токен бота из файла .env
    
    # параметры подключения для бд из файла .env

    DB_HOST = os.getenv('DB_HOST')
    DB_PORT = os.getenv('DB_PORT')
    DB_NAME = os.getenv('POSTGRES_DB')
    DB_USER = os.getenv('POSTGRES_USER')
    DB_PASS = os.getenv('POSTGRES_PASSWORD')
    enable_message_streaming = os.getenv("MESSAGE_STREAMING") == "True"
    BASE_URL = os.getenv("BASE_URL")

    @property
    def DATABASE_URL(self):
        return f'postgresql+psycopg2://{self.DB_USER}:{self.DB_PASS}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}'

config = Config()
# print(config.enable_message_streaming)
