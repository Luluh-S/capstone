"""Talks to Supabase over its REST APIs (Auth, PostgREST, Storage) with httpx.

Every call carries the lawyer's access token, never the service_role key,
so Row Level Security in schema.sql applies to everything the backend does.
"""
import httpx

from . import config


class SupabaseError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def error_message(response):
    try:
        body = response.json()
    except ValueError:
        return response.text[:300] or f"HTTP {response.status_code}"
    if isinstance(body, dict):
        for key in ("msg", "message", "error_description", "error"):
            if body.get(key):
                return str(body[key])
    return str(body)[:300]


class Supabase:
    def __init__(self, url=None, anon_key=None, transport=None, timeout=30):
        self.url = (url or config.SUPABASE_URL).rstrip("/")
        self.key = anon_key or config.SUPABASE_ANON_KEY
        if not self.url or not self.key:
            raise SupabaseError(503, "Supabase not set: SUPABASE_URL / SUPABASE_ANON_KEY")
        self.http = httpx.Client(transport=transport, timeout=timeout)

    def headers(self, token=None, **extra):
        return {"apikey": self.key, "Authorization": f"Bearer {token or self.key}", **extra}

    def call(self, method, path, token=None, headers=None, **kwargs):
        response = self.http.request(method, self.url + path,
                                     headers=self.headers(token, **(headers or {})), **kwargs)
        if response.status_code >= 400:
            raise SupabaseError(response.status_code, error_message(response))
        if not response.content:
            return None
        if response.headers.get("content-type", "").startswith("application/json"):
            return response.json()
        return response.content

    # ---------- auth ----------
    def sign_up(self, email, password, full_name, redirect_to=None):
        return self.call("POST", "/auth/v1/signup", params={"redirect_to": redirect_to} if redirect_to else None,
                         json={"email": email, "password": password, "data": {"full_name": full_name}})

    def resend_confirmation(self, email, redirect_to=None):
        body = {"type": "signup", "email": email}
        if redirect_to:
            body["options"] = {"email_redirect_to": redirect_to}
        self.call("POST", "/auth/v1/resend", params={"redirect_to": redirect_to} if redirect_to else None, json=body)

    def send_password_reset(self, email, redirect_to=None):
        """Emails a link that signs the user in (type=recovery) so they can set a new password."""
        self.call("POST", "/auth/v1/recover", params={"redirect_to": redirect_to} if redirect_to else None,
                  json={"email": email})

    def update_user(self, token, password=None, data=None):
        body = {}
        if password:
            body["password"] = password
        if data:
            body["data"] = data
        return self.call("PUT", "/auth/v1/user", token=token, json=body)

    def sign_in(self, email, password):
        return self.call("POST", "/auth/v1/token", params={"grant_type": "password"},
                         json={"email": email, "password": password})

    def refresh(self, refresh_token):
        return self.call("POST", "/auth/v1/token", params={"grant_type": "refresh_token"},
                         json={"refresh_token": refresh_token})

    def sign_out(self, token):
        self.call("POST", "/auth/v1/logout", token=token)

    def get_user(self, token):
        """Checks the token with Supabase Auth: expired, signed out or fake tokens fail here."""
        return self.call("GET", "/auth/v1/user", token=token)

    # ---------- database ----------
    def select(self, token, table, filters=None, order=None, limit=None, columns="*"):
        params = {"select": columns}
        for column, value in (filters or {}).items():
            params[column] = f"eq.{value}"
        if order:
            params["order"] = order
        if limit:
            params["limit"] = str(limit)
        return self.call("GET", f"/rest/v1/{table}", token=token, params=params)

    def insert(self, token, table, row):
        rows = self.call("POST", f"/rest/v1/{table}", token=token, json=row,
                         headers={"Prefer": "return=representation"})
        return rows[0]

    def select_all(self, token, table, filters=None, order=None, columns="*", page=1000):
        """Every row, in pages: PostgREST returns at most 1000 rows per request."""
        rows, offset = [], 0
        while True:
            params = {"select": columns, "limit": str(page), "offset": str(offset)}
            for column, value in (filters or {}).items():
                params[column] = f"eq.{value}"
            if order:
                params["order"] = order
            batch = self.call("GET", f"/rest/v1/{table}", token=token, params=params) or []
            rows += batch
            if len(batch) < page:
                return rows
            offset += page

    def insert_many(self, token, table, rows):
        if not rows:
            return []
        return self.call("POST", f"/rest/v1/{table}", token=token, json=rows,
                         headers={"Prefer": "return=representation"})

    def upsert(self, token, table, row):
        """Insert, or update the row with the same id."""
        rows = self.call("POST", f"/rest/v1/{table}", token=token, json=row, params={"on_conflict": "id"},
                         headers={"Prefer": "return=representation,resolution=merge-duplicates"})
        return rows[0]

    def delete(self, token, table, filters):
        params = {column: f"eq.{value}" for column, value in filters.items()}
        return self.call("DELETE", f"/rest/v1/{table}", token=token, params=params,
                         headers={"Prefer": "return=representation"}) or []

    def update(self, token, table, filters, values):
        params = {column: f"eq.{value}" for column, value in filters.items()}
        return self.call("PATCH", f"/rest/v1/{table}", token=token, params=params, json=values,
                         headers={"Prefer": "return=representation"})

    # ---------- storage ----------
    def upload(self, token, path, data, content_type):
        self.call("POST", f"/storage/v1/object/{config.BUCKET}/{path}", token=token, content=data,
                  headers={"Content-Type": content_type, "x-upsert": "false"})

    def download(self, token, path):
        return self.call("GET", f"/storage/v1/object/authenticated/{config.BUCKET}/{path}", token=token)
