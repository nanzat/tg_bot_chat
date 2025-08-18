from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from models import Base, User
from config import config
import logging



logger = logging.getLogger(__name__)

class Database:
    def __init__(self):
        self.engine = create_engine(
            config.DATABASE_URL,
            pool_size=10, 
            max_overflow=20, 
            pool_pre_ping=True  
        )
        
        self.session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False, 
            expire_on_commit=False 
        )
        
        self.Session = scoped_session(self.session_factory)

    def create_tables(self):
        Base.metadata.create_all(self.engine)
        
    def get_session(self):
        return self.Session()
    
    def close_session(self):
        self.Session.remove()

    def check_if_user_exists(self, user_id: int):
        session = self.get_session()
        try:
            if session.query(User).filter_by(id=user_id).first():
                return True
            else:
                return False
        finally:
            session.close()
    
    def add_new_user(
            self,
            user_id: int,
            chat_id: int,
            user_name: str="",
            first_name: str="",
            last_name: str="",
            ):
        if not self.check_if_user_exists(user_id=user_id):
            new_user = User(id=user_id,
                            chat_id=chat_id,
                            username=user_name,
                            first_name=first_name,
                            last_name=last_name)
            session = self.get_session()
            try:
                session.add(new_user)
                session.commit()
            finally:
                session.close()
            
    def clean_messages(self, user_id: int):
        if not self.check_if_user_exists(user_id=user_id):
            return
        session = self.get_session()
        try:
            user = session.query(User).filter_by(id=user_id).first()
            user.messages = []
            session.commit()
        finally:
            session.close()
    
    def get_messages(self, user_id: int):
        if not self.check_if_user_exists(user_id=user_id):
            return []
        session = self.get_session()
        try:
            user = session.query(User).filter_by(id=user_id).first()
            return user.messages or [] 
        finally:
            session.close()

    def set_messages(self, user_id: int, messages: list):
        if not self.check_if_user_exists(user_id=user_id):
            return
        session = self.get_session()
        try:
            user = session.query(User).filter_by(id=user_id).first()
            user.messages = messages
            session.commit()
        finally:
            session.close()                

db = Database()
db.create_tables()