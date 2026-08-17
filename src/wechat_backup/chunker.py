from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Set
from wechat_backup.models import ChatMessage, ChatSession
from wechat_backup.exporters.sanitizer import escape_markdown_text, escape_obsidian_tags

@dataclass
class ChatChunk:
    session_name: str
    chunk_id: int
    start_time: int
    end_time: int
    context_header: str
    messages: List[ChatMessage] = field(default_factory=list)
    text: str = ""

def format_message_line(msg: ChatMessage, is_chatroom: bool) -> str:
    """Format a single message line for Markdown and RAG embedding."""
    time_str = msg.datetime_str or str(msg.create_time)
    
    if msg.is_sent_by_me:
        sender_label = "我"
    else:
        sender_label = msg.sender_name or msg.sender_id or "對方"

    safe_text = escape_obsidian_tags(escape_markdown_text(msg.display_text))

    if msg.quote_title or msg.quote_refer:
        ref_who = (msg.quote_refer.get("displayname") or msg.quote_refer.get("fromusr")) if msg.quote_refer else ""
        ref_text = msg.quote_refer.get("content") if msg.quote_refer else ""
        quote_block = f"\n> 💬 引用 @{ref_who}: {ref_text}\n" if (ref_who or ref_text) else ""
        return f"[{time_str}] **{sender_label}**: {msg.quote_title or safe_text}{quote_block}".strip()

    return f"[{time_str}] **{sender_label}**: {safe_text}"

def chunk_chat_session(
    session: ChatSession,
    time_gap_seconds: int = 1800,
    max_messages_per_chunk: int = 50,
    max_chars_per_chunk: int = 4000
) -> List[ChatChunk]:
    """
    Split a chat session into semantic RAG chunks based on idle time gaps and token/length limits.
    Injects contextual retrieval headers into each chunk.
    """
    if not session.messages:
        return []

    sorted_msgs = sorted(session.messages, key=lambda m: (m.create_time, m.local_id))
    chunks: List[ChatChunk] = []

    current_msgs: List[ChatMessage] = []
    current_chars = 0
    chunk_index = 1

    def build_chunk(msgs: List[ChatMessage], c_idx: int) -> ChatChunk:
        if not msgs:
            return None
        start_ts = msgs[0].create_time
        end_ts = msgs[-1].create_time
        start_dt = datetime.fromtimestamp(start_ts).strftime("%Y-%m-%d %H:%M:%S")
        end_dt = datetime.fromtimestamp(end_ts).strftime("%Y-%m-%d %H:%M:%S")
        
        # Collect distinct participants
        participants: Set[str] = set()
        for m in msgs:
            if m.is_sent_by_me:
                participants.add("我")
            elif m.sender_name:
                participants.add(m.sender_name)
            elif m.sender_id:
                participants.add(m.sender_id)
        
        part_str = ", ".join(sorted(list(participants)))
        date_label = datetime.fromtimestamp(start_ts).strftime("%Y-%m-%d")

        ctx_header = (
            f"<!-- Context: 會話 [{session.display_name}] | 日期: [{date_label}] | "
            f"時段: [{start_dt} ~ {end_dt}] | 參與者: [{part_str}] | Chunk #{c_idx} -->"
        )

        formatted_lines = [ctx_header, ""]
        for m in msgs:
            formatted_lines.append(format_message_line(m, session.is_chatroom))

        full_text = "\n".join(formatted_lines)

        return ChatChunk(
            session_name=session.display_name,
            chunk_id=c_idx,
            start_time=start_ts,
            end_time=end_ts,
            context_header=ctx_header,
            messages=msgs,
            text=full_text
        )

    for i, msg in enumerate(sorted_msgs):
        msg_line = format_message_line(msg, session.is_chatroom)
        msg_len = len(msg_line)

        is_time_gap = False
        if current_msgs:
            gap = msg.create_time - current_msgs[-1].create_time
            if gap > time_gap_seconds:
                is_time_gap = True

        is_size_overflow = (
            (len(current_msgs) >= max_messages_per_chunk) or
            (current_chars + msg_len > max_chars_per_chunk and len(current_msgs) > 0)
        )

        if is_time_gap or is_size_overflow:
            chunk = build_chunk(current_msgs, chunk_index)
            if chunk:
                chunks.append(chunk)
                chunk_index += 1
            current_msgs = [msg]
            current_chars = msg_len
        else:
            current_msgs.append(msg)
            current_chars += msg_len

    if current_msgs:
        chunk = build_chunk(current_msgs, chunk_index)
        if chunk:
            chunks.append(chunk)

    return chunks
