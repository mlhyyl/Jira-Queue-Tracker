"""Jira API client for Jira Tracker."""

from __future__ import annotations

import base64
from typing import Any
from urllib.parse import urlparse, urlunparse

from aiohttp import ClientSession, ClientTimeout
from aiohttp.client_exceptions import ClientError


class JiraApiError(Exception):
    """Base exception for Jira API errors."""


class JiraAuthenticationError(JiraApiError):
    """Authentication failed against Jira."""


class JiraQueryError(JiraApiError):
    """The provided JQL query is invalid."""


class JiraApiClient:
    """Simple Jira API client."""

    def __init__(
        self,
        session: ClientSession,
        base_url: str,
        email: str,
        api_token: str,
        verify_ssl: bool,
        use_scoped_token: bool = False,
        cloud_id: str | None = None,
    ) -> None:
        self._session = session
        self._base_url = self._normalize_base_url(base_url)
        self._verify_ssl = verify_ssl
        self._use_scoped_token = use_scoped_token
        self._cloud_id = cloud_id.strip() if cloud_id else None
        self._resolved_cloud_id: str | None = None
        self.last_fetch_info: dict[str, Any] = {}

        auth_raw = f"{email}:{api_token}".encode("utf-8")
        auth_token = base64.b64encode(auth_raw).decode("ascii")
        self._basic_headers = {
            "Accept": "application/json",
            "Authorization": f"Basic {auth_token}",
        }
        self._bearer_headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {api_token}",
        }

    async def async_validate_connection(self, jql: str) -> None:
        """Validate authentication and query."""
        await self.async_get_issues(jql=jql, page_size=1)

    async def async_get_issues(self, jql: str, page_size: int = 100) -> list[dict[str, Any]]:
        """Fetch issues with pagination."""
        issues: list[dict[str, Any]] = []
        start_at = 0
        page_debug: list[dict[str, Any]] = []

        while True:
            payload, endpoint = await self._async_search(
                jql=jql,
                start_at=start_at,
                max_results=page_size,
            )
            issue_items, issue_key = self._extract_issue_items(payload)
            issues.extend(self._parse_issue(issue) for issue in issue_items)

            total = int(payload.get("total", len(issues)))
            fetched = len(issue_items)
            page_debug.append(
                {
                    "endpoint": endpoint,
                    "issue_key": issue_key,
                    "fetched": fetched,
                    "start_at": start_at,
                    "max_results": page_size,
                    "total": total,
                }
            )

            if fetched == 0:
                break

            start_at += fetched
            if start_at >= total:
                break

        self.last_fetch_info = {
            "base_url": self._base_url,
            "use_scoped_token": self._use_scoped_token,
            "configured_cloud_id": self._cloud_id,
            "resolved_cloud_id": self._resolved_cloud_id,
            "jql": jql,
            "page_count": len(page_debug),
            "pages": page_debug,
            "issues_count": len(issues),
        }
        return issues

    async def _async_search(
        self,
        jql: str,
        start_at: int,
        max_results: int,
    ) -> tuple[dict[str, Any], str]:
        """Run a Jira search request."""
        fields = "summary,status,updated,priority,assignee,reporter,created"
        get_params = {
            "jql": jql,
            "fields": fields,
            "startAt": start_at,
            "maxResults": max_results,
        }
        post_payload = {
            "jql": jql,
            "fields": fields.split(","),
            "startAt": start_at,
            "maxResults": max_results,
        }

        search_attempts: list[tuple[str, str, dict[str, Any], dict[str, Any] | None]] = []
        for search_base in await self._async_search_bases():
            search_attempts.extend(
                [
                    ("GET", f"{search_base}/rest/api/3/search", get_params, None),
                    ("POST", f"{search_base}/rest/api/3/search", {}, post_payload),
                    ("GET", f"{search_base}/rest/api/3/search/jql", get_params, None),
                    ("GET", f"{search_base}/rest/api/2/search", get_params, None),
                    ("POST", f"{search_base}/rest/api/2/search", {}, post_payload),
                ]
            )

        last_error: JiraApiError | None = None

        for auth_name, headers in self._auth_header_attempts():
            for method, url, params, json_payload in search_attempts:
                try:
                    if method == "GET":
                        response_ctx = self._session.get(
                            url,
                            params=params,
                            headers=headers,
                            ssl=self._verify_ssl,
                            timeout=ClientTimeout(total=30),
                        )
                    else:
                        response_ctx = self._session.post(
                            url,
                            json=json_payload,
                            headers=headers,
                            ssl=self._verify_ssl,
                            timeout=ClientTimeout(total=30),
                        )

                    async with response_ctx as response:
                        if response.status in (401, 403):
                            message = await self._async_read_error(response)
                            last_error = JiraAuthenticationError(
                                f"Authentication failed using {auth_name}: {message}"
                            )
                            continue

                        if response.status == 400:
                            message = await self._async_read_error(response)
                            # Some Jira deployments reject /search/jql parameters with 400.
                            if url.endswith("/search/jql"):
                                last_error = JiraApiError(
                                    f"Jira search/jql variant rejected request (400): {message}"
                                )
                                continue
                            raise JiraQueryError(message or "Invalid JQL query")

                        # Try the next endpoint variant for unsupported/deprecated paths.
                        if response.status in (404, 405, 410):
                            message = await self._async_read_error(response)
                            last_error = JiraApiError(
                                f"Jira search endpoint not available ({response.status}): {message}"
                            )
                            continue

                        if response.status >= 400:
                            message = await self._async_read_error(response)
                            last_error = JiraApiError(
                                f"Jira request failed with HTTP {response.status}: {message}"
                            )
                            continue

                        data = await response.json()
                except JiraApiError:
                    raise
                except ClientError as err:
                    last_error = JiraApiError(f"Connection to Jira failed: {err}")
                    continue

                if not isinstance(data, dict):
                    last_error = JiraApiError("Unexpected Jira response format")
                    continue

                return data, f"{url} [{auth_name}]"

        if last_error is not None:
            raise last_error

        raise JiraApiError("No Jira search endpoint could be used")

    async def _async_read_error(self, response) -> str:
        """Extract a readable Jira error message."""
        try:
            payload = await response.json()
        except Exception:
            return response.reason or "Unknown error"

        if not isinstance(payload, dict):
            return response.reason or "Unknown error"

        error_messages = payload.get("errorMessages")
        if isinstance(error_messages, list) and error_messages:
            return "; ".join(str(msg) for msg in error_messages)

        errors = payload.get("errors")
        if isinstance(errors, dict) and errors:
            return "; ".join(f"{key}: {value}" for key, value in errors.items())

        return response.reason or "Unknown error"

    def _parse_issue(self, issue: dict[str, Any]) -> dict[str, Any]:
        """Parse Jira issue payload into a compact dict."""
        fields = issue.get("fields") or {}

        status = fields.get("status") or {}
        priority = fields.get("priority") or {}
        assignee = fields.get("assignee") or {}
        reporter = fields.get("reporter") or {}

        key = issue.get("key", "")

        return {
            "key": key,
            "summary": fields.get("summary", ""),
            "status": status.get("name", "Unknown"),
            "status_id": status.get("id", ""),
            "created": fields.get("created", ""),
            "updated": fields.get("updated", ""),
            "priority": priority.get("name", ""),
            "assignee": assignee.get("displayName", "Unassigned"),
            "reporter": reporter.get("displayName", "Unknown"),
            "url": f"{self._base_url}/browse/{key}",
        }

    async def _async_search_bases(self) -> list[str]:
        """Return candidate base URLs for Jira search endpoints."""
        bases: list[str] = []

        if self._use_scoped_token:
            cloud_id = await self._async_resolve_cloud_id()
            if cloud_id:
                bases.append(f"https://api.atlassian.com/ex/jira/{cloud_id}")

        # Keep site URL as fallback (or primary for classic tokens).
        bases.append(self._base_url)

        # De-duplicate while preserving order.
        unique_bases: list[str] = []
        for base in bases:
            if base not in unique_bases:
                unique_bases.append(base)
        return unique_bases

    async def _async_resolve_cloud_id(self) -> str:
        """Resolve cloud ID for scoped-token API calls."""
        if self._cloud_id:
            self._resolved_cloud_id = self._cloud_id
            return self._cloud_id

        if self._resolved_cloud_id:
            return self._resolved_cloud_id

        # Try extracting cloudId when user passes api.atlassian.com URL directly.
        parsed = urlparse(self._base_url)
        path_parts = [part for part in parsed.path.split("/") if part]
        if len(path_parts) >= 3 and path_parts[0] == "ex" and path_parts[1] == "jira":
            self._resolved_cloud_id = path_parts[2]
            return self._resolved_cloud_id

        tenant_info_url = f"{self._base_url}/_edge/tenant_info"
        for _, headers in self._auth_header_attempts():
            try:
                async with self._session.get(
                    tenant_info_url,
                    headers=headers,
                    ssl=self._verify_ssl,
                    timeout=ClientTimeout(total=30),
                ) as response:
                    if response.status >= 400:
                        continue
                    payload = await response.json()
            except (ClientError, ValueError):
                continue

            if not isinstance(payload, dict):
                continue

            cloud_id = payload.get("cloudId") or payload.get("cloudid")
            if isinstance(cloud_id, str) and cloud_id:
                self._resolved_cloud_id = cloud_id
                return cloud_id

        raise JiraApiError(
            "Scoped token mode requires Cloud ID. Provide cloud_id or ensure "
            "Jira URL supports /_edge/tenant_info."
        )

    def _auth_header_attempts(self) -> list[tuple[str, dict[str, str]]]:
        """Return auth header attempts in priority order."""
        if self._use_scoped_token:
            return [
                ("basic", self._basic_headers),
                ("bearer", self._bearer_headers),
            ]
        return [("basic", self._basic_headers)]

    @staticmethod
    def _extract_issue_items(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        """Extract issue list from Jira response variants."""
        for key in ("issues", "values", "results"):
            value = payload.get(key)
            if isinstance(value, list):
                return value, key
        return [], "none"

    @staticmethod
    def _normalize_base_url(base_url: str) -> str:
        """Normalize user-provided Jira URL to site root."""
        raw = base_url.strip()
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")

        scheme = parsed.scheme or "https"
        netloc = parsed.netloc
        path = parsed.path.rstrip("/")

        # If users paste API/filter URLs, keep only site root.
        if "/rest/api/" in path:
            path = path.split("/rest/api/")[0]

        normalized = urlunparse((scheme, netloc, path, "", "", ""))
        return normalized.rstrip("/")
