

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

engine = create_engine(
     "sqlite+libsql:///embedded.db",
     connect_args={
         "sync_url": "libsql://coll-3383b976ddba41d9a13bcacb8c735528-mayson.aws-ap-south-1.turso.io",
         "auth_token": "eyJhbGciOiJFZERTQSIsInR5cCI6IkpXVCJ9.eyJpYXQiOjE3NzMyMzQyMjUsInAiOnsicm9hIjp7Im5zIjpbIjAxOWNkY2ZlLWU2MDEtNzE4Ni05Y2I5LTI1NDBjYjk3YzJhOSJdfSwicnciOnsibnMiOlsiMDE5Y2RjZmUtZTYwMS03MTg2LTljYjktMjU0MGNiOTdjMmE5Il19fSwicmlkIjoiMDk2YTQ0MzMtOGVlYy00N2ViLWIwNDktMTUyNTY4ZDZiZjk1In0.DgSc0BCA_WSH8ru5OwgFvej419yGQYdtfNT7HY9e67CVkAW_6VRMrlPLfDEppgHzx7UZxMCO-8CtZasjEtU2CA",
     },
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)
Base = declarative_base()

