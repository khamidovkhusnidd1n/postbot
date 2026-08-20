from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, scoped_session
from bot.config import DATABASE_URL

# Create engine
engine = create_engine(DATABASE_URL, echo=False, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})

# Create scoped session
db_session = scoped_session(sessionmaker(autocommit=False, autoflush=False, bind=engine))

Base = declarative_base()
Base.query = db_session.query_property()

def init_db():
    """Initialize the database tables."""
    import bot.models  # Import models to register them
    Base.metadata.create_all(bind=engine)
    print("Database tables initialized successfully.")
