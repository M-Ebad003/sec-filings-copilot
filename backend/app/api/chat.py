import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import User, UserClient
from app.chat.messages import earlier_turns, last_user_text
from app.chat.orchestrator import answer_turn
from app.chat.streaming import STREAM_HEADERS
from app.database.chats import (
    create_thread,
    delete_thread,
    get_thread,
    list_threads,
    load_messages,
)
from app.database.users import ensure_user
from app.schemas.chat import (
    CreateThreadRequest,
    MessageHistoryResponse,
    StreamRequest,
    ThreadListResponse,
    ThreadResponse,
)

router = APIRouter(prefix="/chat", tags=["chat"])


def _thread_not_found() -> HTTPException:
    # Same answer for "missing" and "someone else's", so other users' threads stay invisible.
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found"
    )


@router.get("/threads")
async def get_threads(
    user: User,
    client: UserClient,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ThreadListResponse:
    return ThreadListResponse(threads=await list_threads(client, user.id, limit))


@router.post("/threads", status_code=status.HTTP_201_CREATED)
async def post_thread(
    body: CreateThreadRequest, user: User, client: UserClient
) -> ThreadResponse:
    # A brand-new account has no users row yet, and threads reference it.
    await ensure_user(user)
    title = body.title.strip() if body.title else None
    return await create_thread(client, user.id, title)


@router.delete("/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_thread_route(
    thread_id: uuid.UUID, user: User, client: UserClient
) -> None:
    if not await delete_thread(client, thread_id, user.id):
        raise _thread_not_found()


@router.get("/threads/{thread_id}/messages")
async def get_thread_messages(
    thread_id: uuid.UUID, user: User, client: UserClient
) -> MessageHistoryResponse:
    if await get_thread(client, thread_id, user.id) is None:
        raise _thread_not_found()
    return MessageHistoryResponse(messages=await load_messages(client, thread_id))


@router.post("/stream")
async def post_stream(
    body: StreamRequest, user: User, client: UserClient
) -> StreamingResponse:
    # Every check happens before the stream starts, so bad requests get real status codes.
    question = last_user_text(body.messages)
    thread = await get_thread(client, body.thread_id, user.id)
    if thread is None:
        raise _thread_not_found()

    turn = answer_turn(
        client=client,
        thread=thread,
        question=question,
        earlier=earlier_turns(body.messages),
    )
    return StreamingResponse(turn, headers=STREAM_HEADERS)
