from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from datetime import datetime

class MessageType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    VOICE = "voice"
    VIDEO = "video"
    EMOJI = "emoji"
    LOCATION = "location"
    FILE = "file"
    LINK = "link"
    QUOTE = "quote"
    MINIPROGRAM = "miniprogram"
    CHANNELS = "channels"
    SYSTEM = "system"
    REVOKED = "revoked"
    UNKNOWN = "unknown"

@dataclass
class ChatMessage:
    local_id: int
    local_type: int
    msg_type: MessageType
    create_time: int
    status: int
    is_sent_by_me: bool
    display_text: str
    datetime_str: str = ""
    sender_id: str | None = None
    sender_name: str | None = None
    quote_title: str | None = None
    quote_refer: dict[str, Any] | None = None
    url: str | None = None
    media_path: str | None = None
    raw_content: Any = None
    fingerprint: str = ""
    is_revoked: bool = False
    ocr_text: str | None = None
    sub_messages: list['ChatMessage'] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.datetime_str and self.create_time:
            try:
                self.datetime_str = datetime.fromtimestamp(self.create_time).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                self.datetime_str = str(self.create_time)

@dataclass
class ChatSession:
    username: str
    display_name: str
    is_chatroom: bool = False
    is_openim: bool = False
    is_official: bool = False
    avatar_url: str | None = None
    remark: str = ""
    nickname: str = ""
    messages: list[ChatMessage] = field(default_factory=list)

    @property
    def msg_count(self) -> int:
        return len(self.messages)

    @property
    def last_message_time(self) -> int:
        if not self.messages:
            return 0
        return max(m.create_time for m in self.messages)
