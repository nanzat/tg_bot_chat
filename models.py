from sqlalchemy import Column, Integer, String, BigInteger, DateTime, Boolean, JSON
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime, timezone

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'
    
    id = Column(BigInteger, primary_key=True) # id telegram
    chat_id = Column(BigInteger) # id чата telegram
    username = Column(String(100), nullable=True)  # username
    first_name = Column(String(100), nullable=True) # 
    last_name = Column(String(100), nullable=True) #

    messages = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc)) # дата авторизации
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)) # дата последнего изменениыя

    def __repr__(self):
        return f"<User(user_id={self.id}, username={self.username})>"