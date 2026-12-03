"""What the user sees of the coprocessor's start (ADR-0053): a notification while it is being installed or is slow
to start, and a window when the start failed.

All of it is called on Isaac Sim's main thread, by `service/coprocessor.py`, and all of it is optional: headless
(`--no-window`, a container) there is nothing to show, Kit's notification manager may not be loaded, and a failure to
draw must never break the service, so every call returns quietly when the UI is not there. The log and the
Management API (`GET /api/extension/coprocessor`) carry the same states for those cases.

The three methods are the whole interface, on purpose: the progress display is a notification today, and replacing
it with another form (a modal progress window is the alternative under review; the user, 2026-11-30) means changing
`show_progress` and `clear_progress` here and nothing in the service.
"""
from typing import Optional

from amt.dtp.iss.logging import _logger


class CoProcessorStatusUi:
    """The progress notification and the error window. One instance per coprocessor service."""

    def __init__(self):
        self._progress = None  # the notification handle, while one is shown
        self._progress_text: Optional[str] = None
        self._error_window = None

    @property
    def progress_shown(self) -> bool:
        return self._progress is not None

    def show_progress(self, text: str) -> None:
        """Show ``text`` and keep it until `clear_progress` (it carries the notification manager's own Dismiss
        button, so the user can put it away). Showing the same text again changes nothing."""
        if text == self._progress_text and self._progress is not None:
            return
        self.clear_progress()
        try:
            import omni.kit.notification_manager as notifications  # noqa: PLC0415 (Kit only, and optional)
            self._progress = notifications.post_notification(
                text, hide_after_timeout=False, status=notifications.NotificationStatus.INFO)
            self._progress_text = text if self._progress is not None else None
        except Exception as ex:  # noqa: BLE001 (no UI is not an error)
            _logger.trace(f"No notification for the coprocessor's start (no UI?): {ex}")
            self._progress = None
            self._progress_text = None

    def clear_progress(self, done_text: Optional[str] = None) -> None:
        """Take the progress notification away; with ``done_text``, say so for a few seconds, but only when a
        progress notification was showing (a start that was never slow enough to be announced ends silently)."""
        was_shown = self._progress is not None
        if self._progress is not None:
            try:
                self._progress.dismiss()
            except Exception:  # noqa: BLE001
                pass
        self._progress = None
        self._progress_text = None
        if was_shown and done_text:
            try:
                import omni.kit.notification_manager as notifications  # noqa: PLC0415
                notifications.post_notification(done_text, hide_after_timeout=True, duration=4,
                                                status=notifications.NotificationStatus.INFO)
            except Exception:  # noqa: BLE001
                pass

    def show_warning(self, text: str, seconds: int = 5) -> None:
        """Show ``text`` as a warning that goes away by itself after ``seconds``."""
        try:
            import omni.kit.notification_manager as notifications  # noqa: PLC0415 (Kit only, and optional)
            notifications.post_notification(text, hide_after_timeout=True, duration=seconds,
                                            status=notifications.NotificationStatus.WARNING)
        except Exception as ex:  # noqa: BLE001 (no UI is not an error: the log has the warning)
            _logger.trace(f"No notification for the coprocessor's warning (no UI?): {ex}")

    def show_error(self, title: str, message: str, detail: str = "", on_restart=None) -> None:
        """Open a window with the failure: what happened, the coprocessor's own message, and where to read more.
        It stays until the user closes it; with ``on_restart``, a Restart button calls it (and the window closes)."""
        self.clear_progress()
        self.close_error()
        try:
            import omni.ui as ui  # noqa: PLC0415 (Kit only)
            window = ui.Window(title, width=640, height=360)
            with window.frame:
                with ui.VStack(spacing=8):
                    ui.Spacer(height=4)
                    ui.Label(message, word_wrap=True, height=0)
                    if detail:
                        with ui.ScrollingFrame(height=ui.Fraction(1)):
                            ui.Label(detail, word_wrap=True, alignment=ui.Alignment.LEFT_TOP)
                    else:
                        ui.Spacer()
                    with ui.HStack(height=28, spacing=8):
                        ui.Spacer()
                        if on_restart is not None:
                            ui.Button("Restart", width=100, clicked_fn=lambda: self._restart(on_restart))
                        ui.Button("Close", width=100, clicked_fn=self.close_error)
                    ui.Spacer(height=4)
            self._error_window = window
        except Exception as ex:  # noqa: BLE001 (no UI is not an error: the log has the failure)
            _logger.trace(f"No window for the coprocessor's failure (no UI?): {ex}")
            self._error_window = None

    def _restart(self, on_restart) -> None:
        self.close_error()
        try:
            on_restart()
        except Exception as ex:  # noqa: BLE001 (a button must not raise into Kit)
            _logger.error(f"Restarting the coprocessor failed: {ex}")

    def close_error(self) -> None:
        window, self._error_window = self._error_window, None
        if window is not None:
            try:
                window.visible = False
                window.destroy()
            except Exception:  # noqa: BLE001
                pass

    def destroy(self) -> None:
        self.clear_progress()
        self.close_error()
