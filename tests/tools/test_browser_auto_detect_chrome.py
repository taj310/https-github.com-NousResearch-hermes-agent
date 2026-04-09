"""Tests for auto-detection of local Chrome CDP on port 9222."""

import socket
from unittest.mock import MagicMock, Mock, patch

import pytest


WS_URL = "ws://localhost:9222/devtools/browser/abc123"
HTTP_URL = "http://localhost:9222"
VERSION_URL = "http://localhost:9222/json/version"


# ---------------------------------------------------------------------------
# _auto_detect_local_chrome
# ---------------------------------------------------------------------------


class TestAutoDetectLocalChrome:
    def test_returns_empty_when_port_not_listening(self):
        """When nothing is on port 9222, return empty string."""
        from tools.browser_tool import _auto_detect_local_chrome

        with patch("socket.socket") as mock_socket_cls:
            mock_sock = MagicMock()
            mock_sock.connect.side_effect = ConnectionRefusedError("Connection refused")
            mock_socket_cls.return_value = mock_sock

            result = _auto_detect_local_chrome()

        assert result == ""

    def test_returns_empty_on_timeout(self):
        """When the socket times out, return empty string."""
        from tools.browser_tool import _auto_detect_local_chrome

        with patch("socket.socket") as mock_socket_cls:
            mock_sock = MagicMock()
            mock_sock.connect.side_effect = socket.timeout("timed out")
            mock_socket_cls.return_value = mock_sock

            result = _auto_detect_local_chrome()

        assert result == ""

    def test_returns_empty_on_os_error(self):
        """When the socket raises a generic OSError, return empty string."""
        from tools.browser_tool import _auto_detect_local_chrome

        with patch("socket.socket") as mock_socket_cls:
            mock_sock = MagicMock()
            mock_sock.connect.side_effect = OSError("Network unreachable")
            mock_socket_cls.return_value = mock_sock

            result = _auto_detect_local_chrome()

        assert result == ""

    def test_resolves_websocket_url_when_chrome_running(self):
        """When Chrome is on 9222, probe succeeds and resolves the WS URL."""
        from tools.browser_tool import _auto_detect_local_chrome

        with patch("socket.socket") as mock_socket_cls:
            mock_sock = MagicMock()
            mock_sock.connect.return_value = None  # connection succeeds
            mock_socket_cls.return_value = mock_sock

            with patch("tools.browser_tool.requests.get") as mock_get:
                mock_resp = Mock()
                mock_resp.raise_for_status.return_value = None
                mock_resp.json.return_value = {"webSocketDebuggerUrl": WS_URL}
                mock_get.return_value = mock_resp

                result = _auto_detect_local_chrome()

        assert result == WS_URL
        mock_get.assert_called_once_with(VERSION_URL, timeout=10)

    def test_falls_back_to_raw_url_when_discovery_fails(self):
        """If the socket probe succeeds but /json/version fails, fall back."""
        from tools.browser_tool import _auto_detect_local_chrome

        with patch("socket.socket") as mock_socket_cls:
            mock_sock = MagicMock()
            mock_sock.connect.return_value = None
            mock_socket_cls.return_value = mock_sock

            with patch("tools.browser_tool.requests.get", side_effect=RuntimeError("boom")):
                result = _auto_detect_local_chrome()

        # _resolve_cdp_override returns the raw HTTP URL on failure
        assert result == HTTP_URL

    def test_uses_correct_port_and_timeout(self):
        """Verify the socket connects to 127.0.0.1:9222 with timeout=1."""
        from tools.browser_tool import _auto_detect_local_chrome

        with patch("socket.socket") as mock_socket_cls:
            mock_sock = MagicMock()
            mock_sock.connect.side_effect = ConnectionRefusedError("nope")
            mock_socket_cls.return_value = mock_sock

            _auto_detect_local_chrome()

            mock_socket_cls.assert_called_once_with(socket.AF_INET, socket.SOCK_STREAM)
            mock_sock.settimeout.assert_called_once_with(1)
            mock_sock.connect.assert_called_once_with(("127.0.0.1", 9222))


# ---------------------------------------------------------------------------
# _get_session_info integration
# ---------------------------------------------------------------------------


class TestGetSessionInfoAutoDetect:
    """Verify _get_session_info uses auto-detect as a fallback."""

    @pytest.fixture(autouse=True)
    def clear_session_cache(self):
        """Clear the global session cache so each test starts fresh."""
        from tools import browser_tool

        with browser_tool._cleanup_lock:
            browser_tool._active_sessions.clear()
            browser_tool._session_last_activity.clear()
        yield

    def test_uses_auto_detect_when_no_cdp_and_no_cloud(self):
        """When no CDP override and no cloud provider, auto-detect kicks in."""
        from tools.browser_tool import _get_session_info

        with patch("tools.browser_tool._get_cdp_override", return_value=""):
            with patch("tools.browser_tool._get_cloud_provider", return_value=None):
                with patch("tools.browser_tool._auto_detect_local_chrome", return_value=WS_URL):
                    with patch("tools.browser_tool._create_cdp_session") as mock_create:
                        mock_create.return_value = {
                            "session_name": "cdp_test",
                            "cdp_url": WS_URL,
                        }

                        result = _get_session_info("test_task")

        assert result["cdp_url"] == WS_URL
        mock_create.assert_called_once()
        # Verify it was called with the auto-detected URL
        call_args = mock_create.call_args
        assert call_args[0][1] == WS_URL

    def test_falls_to_local_session_when_auto_detect_empty(self):
        """When auto-detect returns empty, fall to _create_local_session."""
        from tools.browser_tool import _get_session_info

        with patch("tools.browser_tool._get_cdp_override", return_value=""):
            with patch("tools.browser_tool._get_cloud_provider", return_value=None):
                with patch("tools.browser_tool._auto_detect_local_chrome", return_value=""):
                    with patch("tools.browser_tool._create_local_session") as mock_local:
                        mock_local.return_value = {
                            "session_name": "local_test",
                            "cdp_url": None,
                        }

                        result = _get_session_info("test_task2")

        assert result["session_name"] == "local_test"
        assert result["cdp_url"] is None
        mock_local.assert_called_once()

    def test_cdp_override_takes_priority_over_auto_detect(self):
        """Explicit BROWSER_CDP_URL should be used, not auto-detect."""
        from tools.browser_tool import _get_session_info

        explicit_cdp = "ws://example.com:9223/devtools/browser/xyz"

        with patch("tools.browser_tool._get_cdp_override", return_value=explicit_cdp):
            with patch("tools.browser_tool._auto_detect_local_chrome") as mock_auto:
                with patch("tools.browser_tool._create_cdp_session") as mock_create:
                    mock_create.return_value = {
                        "session_name": "cdp_explicit",
                        "cdp_url": explicit_cdp,
                    }

                    result = _get_session_info("test_task3")

        # auto_detect should NOT be called when cdp_override is set
        mock_auto.assert_not_called()
        assert result["cdp_url"] == explicit_cdp

    def test_cloud_provider_takes_priority_over_auto_detect(self):
        """Cloud provider should be used before auto-detect."""
        from tools.browser_tool import _get_session_info

        mock_provider = MagicMock()
        mock_provider.create_session.return_value = {
            "session_name": "cloud_session",
            "cdp_url": "ws://cloud.example.com/ws",
        }

        with patch("tools.browser_tool._get_cdp_override", return_value=""):
            with patch("tools.browser_tool._get_cloud_provider", return_value=mock_provider):
                with patch("tools.browser_tool._auto_detect_local_chrome") as mock_auto:
                    result = _get_session_info("test_task4")

        # auto_detect should NOT be called when cloud provider exists
        mock_auto.assert_not_called()
        mock_provider.create_session.assert_called_once()
