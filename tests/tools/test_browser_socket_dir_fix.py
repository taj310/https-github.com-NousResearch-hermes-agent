"""Tests for AGENT_BROWSER_SOCKET_DIR handling in CDP vs local mode.

Regression: when AGENT_BROWSER_SOCKET_DIR is set, agent-browser starts a
Unix socket daemon that hangs indefinitely in CDP mode (--cdp), because the
daemon expects a local Chromium instance rather than an external CDP endpoint.
The fix skips setting this env var when connecting via CDP.
"""

from unittest.mock import MagicMock, patch

import pytest


class TestAgentBrowserSocketDir:
    """Verify AGENT_BROWSER_SOCKET_DIR is not set in CDP mode."""

    @pytest.fixture(autouse=True)
    def clear_session_cache(self):
        from tools import browser_tool

        with browser_tool._cleanup_lock:
            browser_tool._active_sessions.clear()
            browser_tool._session_last_activity.clear()
        yield

    def test_socket_dir_not_set_in_cdp_mode(self):
        """AGENT_BROWSER_SOCKET_DIR should not be set when using --cdp."""
        from tools import browser_tool

        with patch("tools.browser_tool._get_cdp_override", return_value="ws://example.com/ws"):
            with patch("tools.browser_tool._get_cloud_provider", return_value=None):
                with patch("tools.browser_tool._find_agent_browser", return_value="/usr/bin/agent-browser"):
                    with patch("tools.browser_tool.subprocess.Popen") as mock_popen:
                        mock_proc = MagicMock()
                        mock_proc.returncode = 0
                        mock_proc.wait.return_value = None
                        mock_popen.return_value = mock_proc

                        browser_tool._run_browser_command("test", "open", ["https://example.com"])

                        call_kwargs = mock_popen.call_args.kwargs
                        captured_env = call_kwargs.get("env", {})

        assert "AGENT_BROWSER_SOCKET_DIR" not in captured_env

    def test_socket_dir_not_set_in_auto_detect_cdp_mode(self):
        """AGENT_BROWSER_SOCKET_DIR should not be set when auto-detected Chrome CDP is used."""
        from tools import browser_tool

        with patch("tools.browser_tool._get_cdp_override", return_value=""):
            with patch("tools.browser_tool._get_cloud_provider", return_value=None):
                with patch("tools.browser_tool._auto_detect_local_chrome", return_value="ws://localhost:9222/devtools/browser/abc"):
                    with patch("tools.browser_tool._find_agent_browser", return_value="/usr/bin/agent-browser"):
                        with patch("tools.browser_tool.subprocess.Popen") as mock_popen:
                            mock_proc = MagicMock()
                            mock_proc.returncode = 0
                            mock_proc.wait.return_value = None
                            mock_popen.return_value = mock_proc

                            browser_tool._run_browser_command("test_auto", "open", ["https://example.com"])

                            call_kwargs = mock_popen.call_args.kwargs
                            captured_env = call_kwargs.get("env", {})

        assert "AGENT_BROWSER_SOCKET_DIR" not in captured_env

    def test_socket_dir_set_in_local_session_mode(self):
        """AGENT_BROWSER_SOCKET_DIR should be set when using --session (local Chromium mode)."""
        from tools import browser_tool

        with patch("tools.browser_tool._get_cdp_override", return_value=""):
            with patch("tools.browser_tool._get_cloud_provider", return_value=None):
                with patch("tools.browser_tool._auto_detect_local_chrome", return_value=""):
                    with patch("tools.browser_tool._find_agent_browser", return_value="/usr/bin/agent-browser"):
                        with patch("tools.browser_tool.subprocess.Popen") as mock_popen:
                            mock_proc = MagicMock()
                            mock_proc.returncode = 0
                            mock_proc.wait.return_value = None
                            mock_popen.return_value = mock_proc

                            browser_tool._run_browser_command("test_local", "open", ["https://example.com"])

                            call_kwargs = mock_popen.call_args.kwargs
                            captured_env = call_kwargs.get("env", {})

        assert "AGENT_BROWSER_SOCKET_DIR" in captured_env

    def test_cdp_command_uses_correct_backend_args(self):
        """Verify --cdp is used (not --session) when CDP URL is available."""
        from tools import browser_tool

        with patch("tools.browser_tool._get_cdp_override", return_value="ws://example.com/ws"):
            with patch("tools.browser_tool._get_cloud_provider", return_value=None):
                with patch("tools.browser_tool._find_agent_browser", return_value="/usr/bin/agent-browser"):
                    with patch("tools.browser_tool.subprocess.Popen") as mock_popen:
                        mock_proc = MagicMock()
                        mock_proc.returncode = 0
                        mock_proc.wait.return_value = None
                        mock_popen.return_value = mock_proc

                        browser_tool._run_browser_command("test", "open", ["https://example.com"])

                        cmd = mock_popen.call_args.args[0]

        assert "--cdp" in cmd
        assert "--session" not in cmd

    def test_local_command_uses_session_args(self):
        """Verify --session is used (not --cdp) in local Chromium mode."""
        from tools import browser_tool

        with patch("tools.browser_tool._get_cdp_override", return_value=""):
            with patch("tools.browser_tool._get_cloud_provider", return_value=None):
                with patch("tools.browser_tool._auto_detect_local_chrome", return_value=""):
                    with patch("tools.browser_tool._find_agent_browser", return_value="/usr/bin/agent-browser"):
                        with patch("tools.browser_tool.subprocess.Popen") as mock_popen:
                            mock_proc = MagicMock()
                            mock_proc.returncode = 0
                            mock_proc.wait.return_value = None
                            mock_popen.return_value = mock_proc

                            browser_tool._run_browser_command("test_local", "open", ["https://example.com"])

                            cmd = mock_popen.call_args.args[0]

        assert "--session" in cmd
        assert "--cdp" not in cmd
