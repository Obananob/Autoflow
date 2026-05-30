import os
import uuid
from datetime import datetime
from sqlalchemy import create_engine, Column, String, Text, Integer, Boolean, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./autoflow_dev.db")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class LeadSignal(Base):
    __tablename__ = "lead_signals"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    client_id = Column(String, index=True, default="default_client") # For multi-tenancy
    platform = Column(String) # e.g., "Reddit", "HackerNews"
    source_url = Column(String)
    author = Column(String)
    raw_content = Column(Text)
    pain_score = Column(Integer)
    intent_score = Column(Integer)
    relevance_score = Column(Integer)
    total_score = Column(Integer)
    is_high_intent = Column(Boolean)
    suggested_pitch = Column(Text)
    analysis_reasoning = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

def init_db():
    """Initialize schema by generating tables."""
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        print(f"Warning: Database initialization skipped/failed: {e}")

def save_lead_signal(signal_data: dict):
    """Insert lead signal item into database."""
    db = SessionLocal()
    try:
        new_signal = LeadSignal(**signal_data)
        db.add(new_signal)
        db.commit()
        db.refresh(new_signal)
        return new_signal
    except Exception as e:
        print(f"Error saving to database: {e}")
        db.rollback()
    finally:
        db.close()
