"""Veröffentlichen über die Instagram API mit Instagram-Login (graph.instagram.com).

Ablauf laut Meta-Doku: Container anlegen (POST /{ig}/media) → Status prüfen → POST /{ig}/media_publish.
Bilder/Videos müssen unter einer öffentlichen URL liegen; Bilder nur als JPEG.
"""
from __future__ import annotations

import os
import time

import requests

from .design import CHANNEL

HOST = "https://graph.instagram.com"


class InstagramError(RuntimeError):
    pass


class Instagram:
    def __init__(self, token: str | None = None, user_id: str | None = None, version: str | None = None,
                 session: requests.Session | None = None, sleep=time.sleep):
        self.token = token or os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
        if not self.token:
            raise InstagramError("INSTAGRAM_ACCESS_TOKEN fehlt")
        self.version = version or CHANNEL["graph_api_version"]
        self.http = session or requests.Session()
        self.sleep = sleep
        self.user_id = user_id or os.getenv("INSTAGRAM_USER_ID") or self.me()["user_id"]

    # -------------------------------------------------------------- HTTP
    def _call(self, method: str, path: str, **params) -> dict:
        params["access_token"] = self.token
        url = f"{HOST}/{self.version}/{path.lstrip('/')}"
        for attempt in range(3):
            resp = self.http.request(method, url, params=params if method == "GET" else None,
                                     data=params if method != "GET" else None, timeout=60)
            try:
                body = resp.json()
            except ValueError:
                body = {"raw": resp.text[:300]}
            if resp.status_code < 400 and "error" not in body:
                return body
            err = body.get("error", body)
            transient = resp.status_code >= 500 or (isinstance(err, dict) and err.get("is_transient"))
            if transient and attempt < 2:
                self.sleep(10 * (attempt + 1))
                continue
            message = err.get("message") if isinstance(err, dict) else err
            raise InstagramError(f"{method} {path} → HTTP {resp.status_code}: {message}")
        raise InstagramError(f"{method} {path} fehlgeschlagen")

    def me(self) -> dict:
        return self._call("GET", "me", fields="user_id,username")

    def wait_ready(self, container_id: str, timeout: int = 600, interval: int = 15) -> None:
        waited = 0
        while True:
            status = self._call("GET", container_id, fields="status_code,status").get("status_code")
            if status == "FINISHED":
                return
            if status in {"ERROR", "EXPIRED"}:
                detail = self._call("GET", container_id, fields="status")
                raise InstagramError(f"Container {container_id}: {status} {detail.get('status', '')}")
            if waited >= timeout:
                raise InstagramError(f"Container {container_id} nach {timeout}s nicht fertig ({status})")
            self.sleep(interval)
            waited += interval

    def publish_container(self, container_id: str) -> str:
        self.wait_ready(container_id)
        media_id = self._call("POST", f"{self.user_id}/media_publish", creation_id=container_id)["id"]
        return media_id

    # -------------------------------------------------------------- Formate
    def post_image(self, image_url: str, caption: str, alt_text: str = "") -> str:
        params = {"image_url": image_url, "caption": caption}
        if alt_text:
            params["alt_text"] = alt_text[:1000]
        cid = self._call("POST", f"{self.user_id}/media", **params)["id"]
        return self.publish_container(cid)

    def post_carousel(self, image_urls: list[str], caption: str) -> str:
        if len(image_urls) == 1:
            return self.post_image(image_urls[0], caption)
        children = []
        for url in image_urls[:10]:
            child = self._call("POST", f"{self.user_id}/media", image_url=url, is_carousel_item="true")["id"]
            self.wait_ready(child, timeout=120, interval=5)
            children.append(child)
        cid = self._call("POST", f"{self.user_id}/media", media_type="CAROUSEL",
                         children=",".join(children), caption=caption)["id"]
        return self.publish_container(cid)

    def post_reel(self, video_url: str, caption: str, cover_url: str = "") -> str:
        params = {"media_type": "REELS", "video_url": video_url, "caption": caption, "share_to_feed": "true"}
        if cover_url:
            params["cover_url"] = cover_url
        cid = self._call("POST", f"{self.user_id}/media", **params)["id"]
        self.wait_ready(cid, timeout=900, interval=20)
        return self._call("POST", f"{self.user_id}/media_publish", creation_id=cid)["id"]

    def permalink(self, media_id: str) -> str:
        try:
            return self._call("GET", media_id, fields="permalink").get("permalink", "")
        except InstagramError:
            return ""


def refresh_token(token: str, session: requests.Session | None = None) -> dict:
    """Langlebigen Token verlängern (gültig 60 Tage, frühestens 24 h nach Ausstellung)."""
    http = session or requests.Session()
    resp = http.get(f"{HOST}/refresh_access_token",
                    params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=30)
    body = resp.json()
    if resp.status_code >= 400 or "access_token" not in body:
        raise InstagramError(f"Token-Verlängerung fehlgeschlagen: {body.get('error', body)}")
    return body
