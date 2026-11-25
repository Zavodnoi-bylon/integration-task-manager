import sqlite3
import datetime
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from app.domain.constants import STATUS_COMPLETED, STATUS_OPEN

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "database.db"
DB_PATH = os.getenv("HELPDESK_DB_PATH", str(DEFAULT_DB_PATH))
MOSCOW_TZ = ZoneInfo("Europe/Moscow")

def parse_to_moscow_naive(dt_input: datetime.datetime | str | None) -> datetime.datetime:
    """
    Преобразует входное значение во время Москвы (naive, без tzinfo).
    Если входное значение None или некорректно — возвращает текущее московское время.
    Строки парсятся автоматически; для naive datetime предполагается UTC; для aware — конвертация в Москву.
    """
    if not dt_input:
        return datetime.datetime.now(MOSCOW_TZ).replace(tzinfo=None)

    if isinstance(dt_input, str):
        try:
            # Если строка в формате "YYYY-MM-DD HH:MM:SS", считаем её MSK (naive)
            dt = datetime.datetime.strptime(dt_input, "%Y-%m-%d %H:%M:%S")
            return dt  # Возвращаем как есть, без преобразования
        except ValueError:
            try:
                # Пробуем ISO-формат с временной зоной
                dt = datetime.datetime.fromisoformat(dt_input.replace("Z", "+00:00"))
            except ValueError:
                return datetime.datetime.now(MOSCOW_TZ).replace(tzinfo=None)
    else:
        dt = dt_input

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(MOSCOW_TZ).replace(tzinfo=None)

def moscow_timestamp(dt_input: datetime.datetime | str | None = None) -> str:
    """Возвращает московское время в формате, используемом в SQLite."""
    return parse_to_moscow_naive(dt_input).strftime("%Y-%m-%d %H:%M:%S")

def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn

def execute_query(
    query: str,
    params: tuple | None = None,
    fetch_one: bool = False,
) -> list[sqlite3.Row] | sqlite3.Row | None:
    """
    Выполняет SQL-запрос и возвращает результаты.
    Если fetch_one=True — возвращает одну строку или None. Иначе — все строки.
    Фиксирует изменения (commit) только для не-SELECT запросов.
    """
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params or ())
        if query.strip().upper().startswith("SELECT"):
            result = cursor.fetchone() if fetch_one else cursor.fetchall()
        else:
            conn.commit()
            result = None
        return result
    finally:
        conn.close()

def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """Добавляет колонку в старую таблицу, если её ещё нет."""
    columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _ensure_bot_scoped_users(conn: sqlite3.Connection) -> None:
    """Migrates the legacy tg_id primary key to a per-bot user identity."""
    table_info = conn.execute("PRAGMA table_info(users)").fetchall()
    primary_key = [
        row[1]
        for row in sorted(table_info, key=lambda row: row[5])
        if row[5]
    ]
    if primary_key == ["tg_id", "bot_key"]:
        return

    conn.execute('''
        CREATE TABLE users_bot_scoped (
            tg_id INTEGER NOT NULL,
            data_reg TEXT,
            organization TEXT,
            organization_adress TEXT,
            organization_inn TEXT,
            organization_phone TEXT,
            history_ticket TEXT,
            data_ticket TEXT,
            user_name TEXT,
            role TEXT NOT NULL DEFAULT 'client',
            bot_key TEXT NOT NULL DEFAULT 'default',
            PRIMARY KEY (tg_id, bot_key)
        )
    ''')
    conn.execute('''
        INSERT INTO users_bot_scoped (
            tg_id, data_reg, organization, organization_adress,
            organization_inn, organization_phone, history_ticket,
            data_ticket, user_name, role, bot_key
        )
        SELECT
            tg_id, data_reg, organization, organization_adress,
            organization_inn, organization_phone, history_ticket,
            data_ticket, user_name, role, bot_key
        FROM users
    ''')
    conn.execute("DROP TABLE users")
    conn.execute("ALTER TABLE users_bot_scoped RENAME TO users")

def create_tables():
    """
    Создает таблицы базы данных, если они еще не существуют.
    """
    users = '''
        CREATE TABLE IF NOT EXISTS users (
            tg_id INTEGER PRIMARY KEY,
            data_reg TEXT,
            organization TEXT,
            organization_adress TEXT,
            organization_inn TEXT,
            organization_phone TEXT,
            history_ticket TEXT,
            data_ticket TEXT,
            user_name TEXT
        )
    '''
    ticket = '''
        CREATE TABLE IF NOT EXISTS ticket (
            number_ticket INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id_ticket INTEGER,
            organization TEXT,
            addres_ticket TEXT,
            message_ticket TEXT,
            time_ticket TEXT,
            state_ticket TEXT,
            ticket_comm TEXT
        )
    '''
    conn = _connect()
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        with conn:
            conn.execute(users)
            conn.execute(ticket)

            _ensure_column(conn, "users", "role", "TEXT NOT NULL DEFAULT 'client'")
            _ensure_column(conn, "users", "bot_key", "TEXT NOT NULL DEFAULT 'default'")
            _ensure_bot_scoped_users(conn)
            _ensure_column(conn, "users", "active", "INTEGER NOT NULL DEFAULT 1")
            _ensure_column(conn, "ticket", "assigned_to", "INTEGER")
            _ensure_column(conn, "ticket", "updated_at", "TEXT")
            _ensure_column(conn, "ticket", "closed_at", "TEXT")
            _ensure_column(conn, "ticket", "bot_key", "TEXT NOT NULL DEFAULT 'default'")
            _ensure_column(conn, "ticket", "ticket_type", "TEXT NOT NULL DEFAULT 'general'")

            conn.execute('''
                CREATE TABLE IF NOT EXISTS ticket_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_id INTEGER NOT NULL,
                    actor_tg_id INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    from_status TEXT,
                    to_status TEXT,
                    event_text TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(ticket_id) REFERENCES ticket(number_ticket)
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS ticket_draft_intake (
                    bot_key TEXT NOT NULL,
                    author_id INTEGER NOT NULL,
                    chat_id INTEGER NOT NULL,
                    telegram_message_id INTEGER NOT NULL,
                    body TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    PRIMARY KEY (bot_key, author_id, chat_id)
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS ticket_drafts (
                    draft_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bot_key TEXT NOT NULL,
                    author_id INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    source_body TEXT NOT NULL,
                    client_comment TEXT NOT NULL DEFAULT '',
                    edited_body TEXT NOT NULL,
                    source_chat_id INTEGER NOT NULL,
                    source_message_id INTEGER NOT NULL,
                    forward_origin_type TEXT,
                    forward_origin_name TEXT,
                    forward_origin_date TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE (bot_key, source_chat_id, source_message_id)
                )
            ''')
            _ensure_column(conn, "ticket_draft_intake", "consumed_at", "TEXT")
            _ensure_column(conn, "ticket_drafts", "ticket_type", "TEXT")
            conn.execute('''
                CREATE TABLE IF NOT EXISTS forward_batches (
                    batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bot_key TEXT NOT NULL,
                    author_id INTEGER NOT NULL,
                    chat_id INTEGER NOT NULL,
                    state TEXT NOT NULL DEFAULT 'collecting',
                    received_at TEXT NOT NULL,
                    due_at TEXT NOT NULL,
                    window_seconds INTEGER NOT NULL,
                    draft_id INTEGER,
                    created_at TEXT NOT NULL,
                    closed_at TEXT,
                    FOREIGN KEY(draft_id) REFERENCES ticket_drafts(draft_id)
                )
            ''')
            conn.execute('''
                CREATE UNIQUE INDEX IF NOT EXISTS forward_batches_collecting_idx
                ON forward_batches(bot_key, author_id, chat_id)
                WHERE state='collecting'
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS forward_batch_messages (
                    batch_message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    batch_id INTEGER NOT NULL,
                    bot_key TEXT NOT NULL,
                    chat_id INTEGER NOT NULL,
                    telegram_message_id INTEGER NOT NULL,
                    body TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    forward_origin_type TEXT,
                    forward_origin_name TEXT,
                    forward_origin_date TEXT,
                    UNIQUE(bot_key, chat_id, telegram_message_id),
                    UNIQUE(batch_id, telegram_message_id),
                    FOREIGN KEY(batch_id) REFERENCES forward_batches(batch_id)
                )
            ''')
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ticket_owner_status "
                "ON ticket(tg_id_ticket, state_ticket)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ticket_events_ticket "
                "ON ticket_events(ticket_id, event_id)"
            )
            conn.execute(
                "UPDATE ticket SET updated_at = time_ticket WHERE updated_at IS NULL"
            )
    finally:
        conn.close()

def add_user(tg_id: int, data_reg: str, organization: str, organization_adress: str,
             organization_inn: str, organization_phone: str, history_ticket: str = "",
             data_ticket: str = "", user_name: str = "", role: str = "client",
             bot_key: str = "default") -> None:
    """Добавляет нового пользователя в базу данных."""
    query = '''INSERT INTO users (tg_id, data_reg, organization, organization_adress,
                                 organization_inn, organization_phone, history_ticket,
                                 data_ticket, user_name, role, bot_key)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'''
    execute_query(query, (tg_id, data_reg, organization, organization_adress,
                         organization_inn, organization_phone, history_ticket,
                         data_ticket, user_name, role, bot_key))

def ensure_user(tg_id: int, data_reg: str, user_name: str,
                role: str, bot_key: str) -> None:
    """Создаёт пользователя или актуализирует его Telegram-имя и роль."""
    query = '''
        INSERT INTO users (
            tg_id, data_reg, organization, organization_adress,
            organization_inn, organization_phone, history_ticket,
            data_ticket, user_name, role, bot_key
        ) VALUES (?, ?, '', '', '', '', '', '', ?, ?, ?)
        ON CONFLICT(tg_id, bot_key) DO UPDATE SET
            user_name = excluded.user_name,
            role = CASE WHEN users.active THEN excluded.role ELSE users.role END
    '''
    execute_query(query, (tg_id, data_reg, user_name, role, bot_key))


def sync_user_roles(bot_key: str, admin_ids: frozenset[int],
                    technician_ids: frozenset[int]) -> None:
    """Synchronizes persisted audit roles with the active bot configuration."""
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "UPDATE users SET role = 'client' WHERE bot_key = ? AND active = 1",
                (bot_key,),
            )
            if technician_ids:
                placeholders = ",".join("?" for _ in technician_ids)
                conn.execute(
                    f"UPDATE users SET role = 'technician' "
                    f"WHERE bot_key = ? AND active = 1 AND tg_id IN ({placeholders})",
                    (bot_key, *sorted(technician_ids)),
                )
            if admin_ids:
                placeholders = ",".join("?" for _ in admin_ids)
                conn.execute(
                    f"UPDATE users SET role = 'admin' "
                    f"WHERE bot_key = ? AND active = 1 AND tg_id IN ({placeholders})",
                    (bot_key, *sorted(admin_ids)),
                )
    finally:
        conn.close()

def get_user_by_id(tg_id: int, bot_key: str | None = None) -> dict | None:
    """Возвращает информацию о пользователе по Telegram ID."""
    query = "SELECT * FROM users WHERE tg_id = ?"
    params: tuple = (tg_id,)
    if bot_key is not None:
        query += " AND bot_key = ?"
        params = (tg_id, bot_key)
    row = execute_query(query, params, fetch_one=True)
    return dict(row) if row else None


def save_draft_intake(bot_key: str, author_id: int, chat_id: int,
                      message_id: int, body: str, received_at: str) -> None:
    execute_query(
        '''
        INSERT INTO ticket_draft_intake (
            bot_key, author_id, chat_id, telegram_message_id, body, received_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(bot_key, author_id, chat_id) DO UPDATE SET
            telegram_message_id=excluded.telegram_message_id,
            body=excluded.body,
            received_at=excluded.received_at,
            consumed_at=NULL
        ''',
        (bot_key, author_id, chat_id, message_id, body.strip(), received_at),
    )


def create_forwarded_draft(
    bot_key: str,
    author_id: int,
    source_chat_id: int,
    source_message_id: int,
    source_body: str,
    forward_origin_type: str | None,
    forward_origin_name: str | None,
    forward_origin_date: str | None,
    created_at: str,
) -> dict:
    conn = _connect()
    try:
        with conn:
            pending = conn.execute(
                '''
                SELECT body FROM ticket_draft_intake
                WHERE bot_key=? AND author_id=? AND chat_id=?
                  AND datetime(received_at) BETWEEN datetime(?, '-10 minutes')
                                                AND datetime(?)
                ''',
                (bot_key, author_id, source_chat_id, created_at, created_at),
            ).fetchone()
            conn.execute(
                "DELETE FROM ticket_draft_intake "
                "WHERE bot_key=? AND author_id=? AND chat_id=?",
                (bot_key, author_id, source_chat_id),
            )
            conn.execute(
                '''
                INSERT INTO ticket_drafts (
                    bot_key, author_id, source_body, client_comment, edited_body,
                    source_chat_id, source_message_id, forward_origin_type,
                    forward_origin_name, forward_origin_date, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(bot_key, source_chat_id, source_message_id) DO NOTHING
                ''',
                (
                    bot_key, author_id, source_body.strip(),
                    pending["body"] if pending else "", source_body.strip(),
                    source_chat_id, source_message_id, forward_origin_type,
                    forward_origin_name, forward_origin_date, created_at, created_at,
                ),
            )
            row = conn.execute(
                '''
                SELECT draft_id,bot_key AS profile_key,author_id,status,
                       source_body,client_comment,edited_body,source_chat_id,
                       source_message_id,created_at
                FROM ticket_drafts
                WHERE bot_key=? AND source_chat_id=? AND source_message_id=?
                ''',
                (bot_key, source_chat_id, source_message_id),
            ).fetchone()
            if row is None:
                raise RuntimeError("Unable to load forwarded draft")
            return dict(row)
    finally:
        conn.close()


def append_forwarded_message(
    bot_key: str,
    author_id: int,
    chat_id: int,
    message_id: int,
    body: str,
    received_at: str,
    window_seconds: int,
    forward_origin_type: str | None,
    forward_origin_name: str | None,
    forward_origin_date: str | None,
) -> str:
    conn = _connect()
    try:
        with conn:
            duplicate = conn.execute(
                """
                SELECT 1 FROM forward_batch_messages
                WHERE bot_key=? AND chat_id=? AND telegram_message_id=?
                """,
                (bot_key, chat_id, message_id),
            ).fetchone()
            if duplicate is not None:
                return "duplicate"
            batch = conn.execute(
                """
                SELECT batch_id,due_at FROM forward_batches
                WHERE bot_key=? AND author_id=? AND chat_id=?
                  AND state='collecting'
                """,
                (bot_key, author_id, chat_id),
            ).fetchone()
            state = "appended"
            if batch is not None and received_at >= batch["due_at"]:
                conn.execute(
                    "UPDATE forward_batches SET state='ready' WHERE batch_id=?",
                    (batch["batch_id"],),
                )
                batch = None
            if batch is None:
                state = "new"
                due_at = (
                    datetime.datetime.strptime(received_at, "%Y-%m-%d %H:%M:%S")
                    + datetime.timedelta(seconds=window_seconds)
                ).strftime("%Y-%m-%d %H:%M:%S")
                cursor = conn.execute(
                    """
                    INSERT INTO forward_batches
                        (bot_key,author_id,chat_id,state,received_at,due_at,
                         window_seconds,created_at)
                    VALUES (?,?,?,'collecting',?,?,?,?)
                    """,
                    (
                        bot_key,
                        author_id,
                        chat_id,
                        received_at,
                        due_at,
                        window_seconds,
                        received_at,
                    ),
                )
                batch_id = int(cursor.lastrowid)
            else:
                batch_id = int(batch["batch_id"])
            conn.execute(
                """
                INSERT INTO forward_batch_messages
                    (batch_id,bot_key,chat_id,telegram_message_id,body,received_at,
                     forward_origin_type,forward_origin_name,forward_origin_date)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    batch_id,
                    bot_key,
                    chat_id,
                    message_id,
                    body.strip(),
                    received_at,
                    forward_origin_type,
                    forward_origin_name,
                    forward_origin_date,
                ),
            )
            return state
    finally:
        conn.close()


def finalize_due_forward_batches(
    bot_key: str,
    now: str,
    limit: int = 20,
) -> list[dict]:
    conn = _connect()
    completed: list[dict] = []
    try:
        while len(completed) < limit:
            with conn:
                batch = conn.execute(
                    """
                    SELECT * FROM forward_batches
                    WHERE bot_key=? AND state IN ('collecting','ready')
                      AND due_at <= ?
                    ORDER BY due_at,batch_id LIMIT 1
                    """,
                    (bot_key, now),
                ).fetchone()
                if batch is None:
                    break
                messages = conn.execute(
                    """
                    SELECT * FROM forward_batch_messages WHERE batch_id=?
                    ORDER BY telegram_message_id,batch_message_id
                    """,
                    (batch["batch_id"],),
                ).fetchall()
                if not messages:
                    raise RuntimeError("Forward batch has no messages")
                source_body = "\n\n".join(row["body"] for row in messages)
                first = messages[0]
                intake = conn.execute(
                    """
                    SELECT body FROM ticket_draft_intake
                    WHERE bot_key=? AND author_id=? AND chat_id=?
                      AND consumed_at IS NULL
                      AND datetime(received_at) BETWEEN datetime(?, '-10 minutes')
                                                AND datetime(?)
                    """,
                    (
                        bot_key,
                        batch["author_id"],
                        batch["chat_id"],
                        batch["received_at"],
                        batch["received_at"],
                    ),
                ).fetchone()
                conn.execute(
                    """
                    INSERT OR IGNORE INTO ticket_drafts
                        (bot_key,author_id,status,source_body,client_comment,
                         edited_body,source_chat_id,source_message_id,
                         forward_origin_type,forward_origin_name,forward_origin_date,
                         created_at,updated_at,ticket_type)
                    VALUES (?,?,'draft',?,?,?,?,?,?,?,?,?,?,NULL)
                    """,
                    (
                        bot_key,
                        batch["author_id"],
                        source_body,
                        intake["body"] if intake else "",
                        source_body,
                        batch["chat_id"],
                        first["telegram_message_id"],
                        first["forward_origin_type"],
                        first["forward_origin_name"],
                        first["forward_origin_date"],
                        batch["received_at"],
                        now,
                    ),
                )
                draft = conn.execute(
                    """
                    SELECT draft_id,bot_key AS profile_key,author_id,status,
                           source_body,client_comment,edited_body,source_chat_id,
                           source_message_id,created_at
                    FROM ticket_drafts
                    WHERE bot_key=? AND source_chat_id=? AND source_message_id=?
                    """,
                    (bot_key, batch["chat_id"], first["telegram_message_id"]),
                ).fetchone()
                conn.execute(
                    """
                    UPDATE forward_batches
                    SET state='closed',draft_id=?,closed_at=? WHERE batch_id=?
                    """,
                    (draft["draft_id"], now, batch["batch_id"]),
                )
                if intake is not None:
                    conn.execute(
                        """
                        UPDATE ticket_draft_intake SET consumed_at=?
                        WHERE bot_key=? AND author_id=? AND chat_id=?
                          AND consumed_at IS NULL
                        """,
                        (now, bot_key, batch["author_id"], batch["chat_id"]),
                    )
                completed.append(dict(draft))
        return completed
    finally:
        conn.close()

def update_user_field(tg_id: int, field_name: str, value: str,
                      bot_key: str | None = None) -> None:
    """Обновляет указанное поле пользователя."""
    allowed_fields = {
        'history_ticket', 'data_ticket', 'user_name', 'role', 'bot_key'
    }
    if field_name not in allowed_fields:
        raise ValueError(f"Unsupported user field: {field_name}")
    query = f"UPDATE users SET {field_name} = ? WHERE tg_id = ?"
    params: tuple = (value, tg_id)
    if bot_key is not None:
        query += " AND bot_key = ?"
        params = (value, tg_id, bot_key)
    execute_query(query, params)

def add_ticket(tg_id_ticket: int, organization: str, addres_ticket: str, message_ticket: str,
               time_ticket: str, state_ticket: str, ticket_comm: str,
               assigned_to: int | None = None, bot_key: str = "default",
               request_key: str | None = None,
               ticket_type: str = "general") -> int:
    """Атомарно создаёт тикет и возвращает ID именно этой записи."""
    conn = _connect()
    try:
        with conn:
            cursor = conn.execute('''
                INSERT INTO ticket (
                    tg_id_ticket, organization, addres_ticket, message_ticket,
                    time_ticket, state_ticket, ticket_comm, assigned_to,
                    updated_at, closed_at, bot_key, ticket_type
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                tg_id_ticket, organization, addres_ticket, message_ticket,
                time_ticket, state_ticket, ticket_comm, assigned_to,
                time_ticket,
                time_ticket if state_ticket == STATUS_COMPLETED else None,
                bot_key,
                ticket_type,
            ))
            ticket_id = int(cursor.lastrowid)
            conn.execute('''
                INSERT INTO ticket_events (
                    ticket_id, actor_tg_id, event_type,
                    from_status, to_status, event_text, created_at
                ) VALUES (?, ?, 'created', NULL, ?, NULL, ?)
            ''', (ticket_id, tg_id_ticket, state_ticket, time_ticket))
            return ticket_id
    finally:
        conn.close()

def get_last_ticket_number() -> int:
    """Возвращает номер последнего тикета."""
    query = "SELECT number_ticket FROM ticket ORDER BY number_ticket DESC LIMIT 1"
    row = execute_query(query, fetch_one=True)
    return row[0] if row else 0

def get_ticket_count(tg_id: int | None, status: str,
                     bot_key: str | None = None) -> int:
    """Возвращает количество тикетов с указанным статусом. Если tg_id=None — для всех пользователей."""
    query = "SELECT COUNT(*) FROM ticket WHERE state_ticket = ?"
    params = (status,)
    if tg_id is not None:
        query += " AND tg_id_ticket = ?"
        params = (status, tg_id)
    if bot_key is not None:
        query += " AND bot_key = ?"
        params += (bot_key,)
    row = execute_query(query, params, fetch_one=True)
    return row[0] if row else 0

def _ticket_mapping(row: sqlite3.Row) -> dict:
    return {
        "ticket_id": row["number_ticket"],
        "owner_id": row["tg_id_ticket"],
        "body": row["message_ticket"],
        "created_at": row["time_ticket"],
        "status": row["state_ticket"],
        "latest_comment": row["ticket_comm"],
        "assigned_to": row["assigned_to"],
        "updated_at": row["updated_at"],
        "closed_at": row["closed_at"],
        "bot_key": row["bot_key"],
        "ticket_type": row["ticket_type"],
    }


def get_tickets_in_progress_by_user_id(tg_id: int) -> list[dict]:
    """Возвращает список тикетов пользователя в статусе "В работе"."""
    return get_tickets_by_user(tg_id, STATUS_OPEN, limit=100)

def get_tickets_by_user(tg_id: int, status: str,
                        limit: int = 8, offset: int = 0,
                        bot_key: str | None = None) -> list[dict]:
    query = '''
        SELECT * FROM ticket
        WHERE tg_id_ticket = ? AND state_ticket = ?
    '''
    params: tuple = (tg_id, status)
    if bot_key is not None:
        query += " AND bot_key = ?"
        params += (bot_key,)
    query += " ORDER BY number_ticket DESC LIMIT ? OFFSET ?"
    params += (limit, offset)
    return [_ticket_mapping(row) for row in execute_query(query, params)]

def get_all_tickets_in_progress(limit: int = 20, offset: int = 0,
                                bot_key: str | None = None) -> list[dict]:
    """Возвращает список всех тикетов в статусе "В работе"."""
    query = '''
        SELECT * FROM ticket
        WHERE state_ticket = ?
    '''
    params: tuple = (STATUS_OPEN,)
    if bot_key is not None:
        query += " AND bot_key = ?"
        params += (bot_key,)
    query += " ORDER BY number_ticket DESC LIMIT ? OFFSET ?"
    params += (limit, offset)
    return [_ticket_mapping(row) for row in execute_query(query, params)]

def get_all_completed_tickets(limit: int = 20, offset: int = 0,
                              bot_key: str | None = None) -> list[dict]:
    """Возвращает последние завершённые тикеты для меню администратора."""
    query = '''
        SELECT *
        FROM ticket
        WHERE state_ticket = ?
    '''
    params: tuple = (STATUS_COMPLETED,)
    if bot_key is not None:
        query += " AND bot_key = ?"
        params += (bot_key,)
    query += " ORDER BY number_ticket DESC LIMIT ? OFFSET ?"
    params += (limit, offset)
    return [_ticket_mapping(row) for row in execute_query(query, params)]

def get_ticket_info(ticket_id: int, bot_key: str | None = None) -> dict | None:
    """Возвращает информацию о тикете по его номеру."""
    query = "SELECT * FROM ticket WHERE number_ticket = ?"
    params: tuple = (ticket_id,)
    if bot_key is not None:
        query += " AND bot_key = ?"
        params = (ticket_id, bot_key)
    row = execute_query(query, params, fetch_one=True)
    return _ticket_mapping(row) if row else None

def update_ticket_status(ticket_id: int, new_status: str) -> None:
    """Совместимость со старым кодом; новые обработчики передают реального автора."""
    change_ticket_status(ticket_id, new_status, actor_tg_id=0)

def change_ticket_status(ticket_id: int, new_status: str,
                         actor_tg_id: int,
                         changed_at: str | None = None,
                         bot_key: str | None = None,
                         idempotency_key: str | None = None) -> bool:
    """Атомарно меняет статус и записывает событие с автором и временем."""
    changed_at = changed_at or moscow_timestamp()
    conn = _connect()
    try:
        with conn:
            query = "SELECT state_ticket FROM ticket WHERE number_ticket = ?"
            params: tuple = (ticket_id,)
            if bot_key is not None:
                query += " AND bot_key = ?"
                params = (ticket_id, bot_key)
            row = conn.execute(query, params).fetchone()
            if not row or row[0] == new_status:
                return False

            old_status = row[0]
            closed_at = changed_at if new_status == STATUS_COMPLETED else None
            conn.execute('''
                UPDATE ticket
                SET state_ticket = ?, updated_at = ?, closed_at = ?
                WHERE number_ticket = ?
            ''', (new_status, changed_at, closed_at, ticket_id))
            conn.execute('''
                INSERT INTO ticket_events (
                    ticket_id, actor_tg_id, event_type,
                    from_status, to_status, event_text, created_at
                ) VALUES (?, ?, 'status_changed', ?, ?, NULL, ?)
            ''', (ticket_id, actor_tg_id, old_status, new_status, changed_at))
            return True
    finally:
        conn.close()

def get_completed_tickets_by_user(tg_id: int) -> list[dict]:
    """Возвращает список завершенных тикетов пользователя."""
    return get_tickets_by_user(tg_id, STATUS_COMPLETED, limit=100)

def update_ticket_comment(ticket_id: int, ticket_comm: str) -> bool:
    """Совместимость со старым кодом; новый код использует add_ticket_comment."""
    add_ticket_comment(ticket_id, actor_tg_id=0, comment=ticket_comm)
    return True

def add_ticket_comment(ticket_id: int, actor_tg_id: int, comment: str,
                       created_at: str | None = None,
                       bot_key: str | None = None,
                       idempotency_key: str | None = None) -> int:
    """Добавляет комментарий, сохраняя все предыдущие записи."""
    created_at = created_at or moscow_timestamp()
    conn = _connect()
    try:
        with conn:
            query = "SELECT 1 FROM ticket WHERE number_ticket = ?"
            params: tuple = (ticket_id,)
            if bot_key is not None:
                query += " AND bot_key = ?"
                params = (ticket_id, bot_key)
            exists = conn.execute(query, params).fetchone()
            if not exists:
                raise ValueError(f"Ticket {ticket_id} does not exist")

            conn.execute('''
                UPDATE ticket
                SET ticket_comm = ?, updated_at = ?
                WHERE number_ticket = ?
            ''', (comment, created_at, ticket_id))
            cursor = conn.execute('''
                INSERT INTO ticket_events (
                    ticket_id, actor_tg_id, event_type,
                    from_status, to_status, event_text, created_at
                ) VALUES (?, ?, 'comment', NULL, NULL, ?, ?)
            ''', (ticket_id, actor_tg_id, comment, created_at))
            return int(cursor.lastrowid)
    finally:
        conn.close()


def add_ticket_public_message(ticket_id: int, actor_tg_id: int, text: str,
                              created_at: str | None = None,
                              bot_key: str | None = None,
                              idempotency_key: str | None = None) -> int:
    """Adds a client-visible message without overwriting internal notes."""
    created_at = created_at or moscow_timestamp()
    conn = _connect()
    try:
        with conn:
            query = "SELECT 1 FROM ticket WHERE number_ticket = ?"
            params: tuple = (ticket_id,)
            if bot_key is not None:
                query += " AND bot_key = ?"
                params = (ticket_id, bot_key)
            if not conn.execute(query, params).fetchone():
                raise ValueError(f"Ticket {ticket_id} does not exist")
            cursor = conn.execute('''
                INSERT INTO ticket_events (
                    ticket_id, actor_tg_id, event_type,
                    from_status, to_status, event_text, created_at
                ) VALUES (?, ?, 'public_message', NULL, NULL, ?, ?)
            ''', (ticket_id, actor_tg_id, text, created_at))
            conn.execute('''
                UPDATE ticket SET updated_at = ? WHERE number_ticket = ?
            ''', (created_at, ticket_id))
            return int(cursor.lastrowid)
    finally:
        conn.close()

def read_ticket_comment(ticket_id: int, bot_key: str | None = None) -> str | None:
    """Читает комментарий существующего тикета."""
    if bot_key is not None and get_ticket_info(ticket_id, bot_key) is None:
        return None
    row = execute_query('''
        SELECT event_text FROM ticket_events
        WHERE ticket_id = ? AND event_type = 'comment'
        ORDER BY event_id DESC LIMIT 1
    ''', (ticket_id,), fetch_one=True)
    if row:
        return row[0]
    legacy_row = execute_query(
        "SELECT ticket_comm FROM ticket WHERE number_ticket = ?",
        (ticket_id,),
        fetch_one=True,
    )
    return legacy_row[0] if legacy_row else None

def get_ticket_events(ticket_id: int, limit: int = 20,
                      bot_key: str | None = None) -> list[dict]:
    """Возвращает хронологию последних событий задачи."""
    if bot_key is not None and get_ticket_info(ticket_id, bot_key) is None:
        return []
    rows = execute_query('''
        SELECT event_id, ticket_id, actor_tg_id, event_type,
               from_status, to_status, event_text, created_at
        FROM ticket_events
        WHERE ticket_id = ?
        ORDER BY event_id DESC
        LIMIT ?
    ''', (ticket_id, limit))
    return [
        {
            "event_id": row["event_id"],
            "ticket_id": row["ticket_id"],
            "actor_id": row["actor_tg_id"],
            "event_type": row["event_type"],
            "from_status": row["from_status"],
            "to_status": row["to_status"],
            "text": row["event_text"],
            "created_at": row["created_at"],
        }
        for row in reversed(rows)
    ]
