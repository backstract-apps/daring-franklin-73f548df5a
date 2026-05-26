from sqlalchemy.orm import Session, aliased
from database import SessionLocal
from sqlalchemy import and_, or_
from typing import *
from loguru import logger
from fastapi import Request, UploadFile, HTTPException, status
from fastapi.responses import RedirectResponse, StreamingResponse
import models, schemas
import boto3
import jwt
from datetime import datetime, timezone, date, time
import requests
import math
import os
import json
import random
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from agents import (
    Agent,
    Runner,
    RunConfig,
    ModelSettings,
    InputGuardrail,
    OutputGuardrail,
)
import agent_session_store as store


load_dotenv()


def convert_to_datetime(date_string):
    if date_string is None:
        return datetime.now()
    if not date_string.strip():
        return datetime.now()
    if "T" in date_string:
        try:
            return datetime.fromisoformat(date_string.replace("Z", "+00:00"))
        except ValueError:
            date_part = date_string.split("T")[0]
            try:
                return datetime.strptime(date_part, "%Y-%m-%d")
            except ValueError:
                return datetime.now()
    else:
        # Try to determine format based on first segment
        parts = date_string.split("-")
        if len(parts[0]) == 4:
            # Likely YYYY-MM-DD format
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        # Try DD-MM-YYYY format
        try:
            return datetime.strptime(date_string, "%d-%m-%Y")
        except ValueError:
            return datetime.now()

        # Fallback: try YYYY-MM-DD if not already tried
        if len(parts[0]) != 4:
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        return datetime.now()


class SessionStoreAdapter:

    def load_session(self, session_id: str) -> dict:
        return store.load_session_memory(session_id)

    def save_session(self, session_id: str, data: dict) -> None:
        store.save_session_memory(session_id, data)


_memory_adapter = SessionStoreAdapter()


async def agent_create_session(body: str):
    """Start a new chat session."""
    meta = store.create_session(title=body, session_id=body)
    return meta


async def agent_get_history(session_id: str):
    """Return the human-readable message history for a session."""
    if not store.get_session(session_id):
        raise HTTPException(404, "Session not found")
    messages = store.get_chat_history(session_id)
    return {"session_id": session_id, "messages": messages}


async def _agent_generate_title(
    first_message: str, run_config: RunConfig, agent: Agent
) -> str:
    """Ask the LLM for a short 4-word session title from the first user message."""
    try:
        result = await asyncio.wait_for(
            Runner.run(
                agent,
                f"Give a 4-word title (no quotes, no punctuation) that summarises this message: {first_message[:300]}",
                run_config=run_config,
            ),
            timeout=15,
        )
        title = str(result.final_output).strip()[:60]
        return title if title else first_message[:40]
    except Exception:
        return first_message[:40]


async def get_votes(
    request: Request,
    db: Session,
):

    query = db.query(models.Votes)

    votes_all = query.all()
    votes_all = (
        [new_data.to_dict() for new_data in votes_all] if votes_all else votes_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"votes_all": votes_all},
    }
    return res


async def get_votes_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Votes)
    query = query.filter(and_(models.Votes.id == id))

    votes_one = query.first()

    votes_one = (
        (votes_one.to_dict() if hasattr(votes_one, "to_dict") else vars(votes_one))
        if votes_one
        else votes_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"votes_one": votes_one},
    }
    return res


async def post_votes(
    request: Request,
    db: Session,
    raw_data: schemas.PostVotes,
):
    pitch_id: Union[int, float] = raw_data.pitch_id
    user_id: Union[int, float] = raw_data.user_id
    vote_type: str = raw_data.vote_type
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "user_id": user_id,
        "pitch_id": pitch_id,
        "vote_type": vote_type,
        "created_at_dt": created_at_dt,
    }
    new_votes = models.Votes(**record_to_be_added)
    db.add(new_votes)
    db.commit()
    db.refresh(new_votes)
    votes_inserted_record = new_votes.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"votes_inserted_record": votes_inserted_record},
    }
    return res


async def put_votes_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutVotesId,
):
    id: Union[int, float] = raw_data.id
    pitch_id: Union[int, float] = raw_data.pitch_id
    user_id: Union[int, float] = raw_data.user_id
    vote_type: str = raw_data.vote_type
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Votes)
    query = query.filter(and_(models.Votes.id == id))
    votes_edited_record = query.first()

    if votes_edited_record:
        for key, value in {
            "id": id,
            "user_id": user_id,
            "pitch_id": pitch_id,
            "vote_type": vote_type,
            "created_at_dt": created_at_dt,
        }.items():
            setattr(votes_edited_record, key, value)

        db.commit()

        db.refresh(votes_edited_record)

        votes_edited_record = (
            votes_edited_record.to_dict()
            if hasattr(votes_edited_record, "to_dict")
            else vars(votes_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"votes_edited_record": votes_edited_record},
    }
    return res


async def delete_votes_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Votes)
    query = query.filter(and_(models.Votes.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        votes_deleted = record_to_delete.to_dict()
    else:
        votes_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"votes_deleted": votes_deleted},
    }
    return res


async def get_pitches(
    request: Request,
    db: Session,
):

    query = db.query(models.Pitches)

    pitches_all = query.all()
    pitches_all = (
        [new_data.to_dict() for new_data in pitches_all] if pitches_all else pitches_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"pitches_all": pitches_all},
    }
    return res


async def get_pitches_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Pitches)
    query = query.filter(and_(models.Pitches.id == id))

    pitches_one = query.first()

    pitches_one = (
        (
            pitches_one.to_dict()
            if hasattr(pitches_one, "to_dict")
            else vars(pitches_one)
        )
        if pitches_one
        else pitches_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"pitches_one": pitches_one},
    }
    return res


async def post_pitches(
    request: Request,
    db: Session,
    raw_data: schemas.PostPitches,
):
    user_id: Union[int, float] = raw_data.user_id
    title: str = raw_data.title
    description: str = raw_data.description
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "title": title,
        "user_id": user_id,
        "description": description,
        "created_at_dt": created_at_dt,
    }
    new_pitches = models.Pitches(**record_to_be_added)
    db.add(new_pitches)
    db.commit()
    db.refresh(new_pitches)
    pitches_inserted_record = new_pitches.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"pitches_inserted_record": pitches_inserted_record},
    }
    return res


async def put_pitches_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutPitchesId,
):
    id: Union[int, float] = raw_data.id
    user_id: Union[int, float] = raw_data.user_id
    title: str = raw_data.title
    description: str = raw_data.description
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Pitches)
    query = query.filter(and_(models.Pitches.id == id))
    pitches_edited_record = query.first()

    if pitches_edited_record:
        for key, value in {
            "id": id,
            "title": title,
            "user_id": user_id,
            "description": description,
            "created_at_dt": created_at_dt,
        }.items():
            setattr(pitches_edited_record, key, value)

        db.commit()

        db.refresh(pitches_edited_record)

        pitches_edited_record = (
            pitches_edited_record.to_dict()
            if hasattr(pitches_edited_record, "to_dict")
            else vars(pitches_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"pitches_edited_record": pitches_edited_record},
    }
    return res


async def delete_pitches_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Pitches)
    query = query.filter(and_(models.Pitches.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        pitches_deleted = record_to_delete.to_dict()
    else:
        pitches_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"pitches_deleted": pitches_deleted},
    }
    return res


async def get_profiles(
    request: Request,
    db: Session,
):

    query = db.query(models.Profiles)

    profiles_all = query.all()
    profiles_all = (
        [new_data.to_dict() for new_data in profiles_all]
        if profiles_all
        else profiles_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_all": profiles_all},
    }
    return res


async def get_profiles_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Profiles)
    query = query.filter(and_(models.Profiles.id == id))

    profiles_one = query.first()

    profiles_one = (
        (
            profiles_one.to_dict()
            if hasattr(profiles_one, "to_dict")
            else vars(profiles_one)
        )
        if profiles_one
        else profiles_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_one": profiles_one},
    }
    return res


async def post_profiles(
    request: Request,
    db: Session,
    raw_data: schemas.PostProfiles,
):
    user_id: Union[int, float] = raw_data.user_id
    username: str = raw_data.username
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "user_id": user_id,
        "username": username,
        "created_at_dt": created_at_dt,
    }
    new_profiles = models.Profiles(**record_to_be_added)
    db.add(new_profiles)
    db.commit()
    db.refresh(new_profiles)
    profiles_inserted_record = new_profiles.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_inserted_record": profiles_inserted_record},
    }
    return res


async def put_profiles_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutProfilesId,
):
    id: Union[int, float] = raw_data.id
    user_id: Union[int, float] = raw_data.user_id
    username: str = raw_data.username
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Profiles)
    query = query.filter(and_(models.Profiles.id == id))
    profiles_edited_record = query.first()

    if profiles_edited_record:
        for key, value in {
            "id": id,
            "user_id": user_id,
            "username": username,
            "created_at_dt": created_at_dt,
        }.items():
            setattr(profiles_edited_record, key, value)

        db.commit()

        db.refresh(profiles_edited_record)

        profiles_edited_record = (
            profiles_edited_record.to_dict()
            if hasattr(profiles_edited_record, "to_dict")
            else vars(profiles_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_edited_record": profiles_edited_record},
    }
    return res


async def delete_profiles_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Profiles)
    query = query.filter(and_(models.Profiles.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        profiles_deleted = record_to_delete.to_dict()
    else:
        profiles_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_deleted": profiles_deleted},
    }
    return res


async def get_users(
    request: Request,
    db: Session,
):

    query = db.query(models.Users)

    users_all = query.all()
    users_all = (
        [new_data.to_dict() for new_data in users_all] if users_all else users_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_all": users_all},
    }
    return res


async def get_users_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    users_one = query.first()

    users_one = (
        (users_one.to_dict() if hasattr(users_one, "to_dict") else vars(users_one))
        if users_one
        else users_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_one": users_one},
    }
    return res


async def post_users(
    request: Request,
    db: Session,
    raw_data: schemas.PostUsers,
):
    email: str = raw_data.email
    password: str = raw_data.password
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "email": email,
        "password": password,
        "created_at_dt": created_at_dt,
    }
    new_users = models.Users(**record_to_be_added)
    db.add(new_users)
    db.commit()
    db.refresh(new_users)
    users_inserted_record = new_users.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_inserted_record": users_inserted_record},
    }
    return res


async def put_users_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutUsersId,
):
    id: Union[int, float] = raw_data.id
    email: str = raw_data.email
    password: str = raw_data.password
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))
    users_edited_record = query.first()

    if users_edited_record:
        for key, value in {
            "id": id,
            "email": email,
            "password": password,
            "created_at_dt": created_at_dt,
        }.items():
            setattr(users_edited_record, key, value)

        db.commit()

        db.refresh(users_edited_record)

        users_edited_record = (
            users_edited_record.to_dict()
            if hasattr(users_edited_record, "to_dict")
            else vars(users_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_edited_record": users_edited_record},
    }
    return res


async def delete_users_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        users_deleted = record_to_delete.to_dict()
    else:
        users_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_deleted": users_deleted},
    }
    return res
