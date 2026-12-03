"""The coprocessor's service: starts it in the background when the extension starts, tells the user and the log
how the start is going, and is where the rest of the extension waits for it (ADR-0053).

Threads: `_service_start` and `_service_stop` run on Isaac Sim's main thread and return at once. The launcher's
worker thread installs (the unbundled zip), launches and waits for the first answer; it calls `_on_state`, which
only logs and records the change. A Kit update subscription, on the main thread, turns the recorded change into the
notification or the error window (`ui/coprocessor_status.py`); it stays for the life of the service, because the
launcher keeps watching a ready coprocessor and may report later that it was lost. A timeline subscription warns at
Play when the coprocessor is not ready.
"""
import threading
import time
from typing import Optional

from amt.dtp.iss.logging import _logger

from .core import Service
from .config import ConfigurationService
from ..__version__ import __version__, same_version
from ..coprocessor.app import CoProcessorApplication


class CoProcessorService(Service):
    _singleton: Optional[Service] = None
    _singleton_intialized = False

    def __new__(cls, *args, **kwargs):
        if cls._singleton is None:
            cls._singleton = super().__new__(cls)
        return cls._singleton

    def __init__(self):
        if self._singleton_intialized:
            return
        self._singleton_intialized = True

        self._application: Optional[CoProcessorApplication] = None
        self._status_ui = None
        self._update_subscription = None
        self._play_subscription = None
        # The latest state change, written by the launcher's worker thread, shown by the main thread
        self._change_lock = threading.Lock()
        self._changed: Optional[tuple] = None  # (state, error, time.monotonic() of the change)
        self._shown_state: Optional[str] = None
        self._progress_since: Optional[float] = None

    @property
    def application(self) -> Optional[CoProcessorApplication]:
        return self._application

    def status(self) -> dict:
        """The coprocessor's state for the Management API: the launcher's snapshot, or ``disabled`` when the
        extension does not start it (`autostart_coprocessor` off: it is run by someone else, or not at all)."""
        if self._application is None:
            return {"state": "disabled", "source": None, "error": None, "version": None, "ready_after_s": None,
                    "lost": False}
        return self._application.status()

    def wait_ready(self, timeout: float = 60.0) -> None:
        """Block until the coprocessor can take a request, at most ``timeout`` seconds; raises the lib's
        `CoProcessorNotReady` otherwise. Returns at once when the extension does not start the coprocessor: the
        request then goes to whatever listens on the port, as before. Call it off the main thread where you can
        (an API route: `asyncio.to_thread`); on the main thread it holds Isaac Sim for as long as it waits."""
        if self._application is not None:
            self._application.wait_ready(timeout)

    def restart(self) -> None:
        """Stop the coprocessor and start it again in the background (the Tier 3 test measures a second start this
        way). Main thread."""
        if self._application is None:
            return
        if self._status_ui is not None:
            self._status_ui.close_error()
        self._application.stop()
        self._shown_state = None
        self._subscribe()
        self._application.start_background()

    def _service_start(self):
        if not ConfigurationService().configuration.autostart_coprocessor:
            # Say so, in the log and for a few seconds in the application: with the setting off nothing starts the
            # coprocessor, and the features that need it fail unless something else serves its port (found
            # 2026-11-30: a settings file with the autostart off looked like an install that did nothing)
            _logger.warning("The coprocessor is not started: 'Autostart CoProcessor' (autostart_coprocessor) is off in"
                            " the ISE configuration. Workpiece generation, geometry conversion and process simulation"
                            " need a coprocessor on port 8013.")
            self._status_ui = self._make_status_ui()
            with self._change_lock:
                self._changed = ("disabled", None, time.monotonic())
            self._subscribe()
            return
        self._subscribe_play()
        self._application = CoProcessorApplication()
        self._application.add_state_listener(self._on_state)
        self._status_ui = self._make_status_ui()
        self._subscribe()
        # Returns at once: the install (the unbundled zip, minutes), the launch and the wait for the first answer
        # run on the launcher's worker thread, so the extension's start and Isaac Sim's UI are not held up
        self._application.start_background()

    def _make_status_ui(self):
        try:
            from ..ui.coprocessor_status import CoProcessorStatusUi  # noqa: PLC0415 (UI, optional)
            return CoProcessorStatusUi()
        except Exception as ex:  # noqa: BLE001
            _logger.trace(f"No status display for the coprocessor: {ex}")
            return None

    def _service_stop(self):
        self._unsubscribe()
        if self._application is not None:
            self._application.stop()
            self._application = None
        if self._status_ui is not None:
            self._status_ui.destroy()
            self._status_ui = None

        self._singleton = None
        self._singleton_intialized = False

    # ---- the launcher's worker thread ----------------------------------------------------------------------

    def _on_state(self, state: str, application: CoProcessorApplication) -> None:
        """A state change, on the thread that made it: log it and leave it for the main thread to show."""
        error = application.error
        with self._change_lock:
            self._changed = (state, error, time.monotonic())
        if state == "installing":
            _logger.info("Installing the coprocessor (first start of the unbundled zip: it downloads its packages,"
                         " which takes several minutes)")
        elif state == "ready":
            self._log_version(application.reported_version)
        elif state == "failed":
            # NOTE (error channel, planned): this is one of the errors a remote operator cannot see without the
            # log. When the common error channel exists (the draft spec in the local scratch docs, "errors over
            # the Management API"), report it there as well; today GET /api/extension/coprocessor carries it.
            _logger.error(f"The coprocessor failed to start: {error}")

    def _log_version(self, version: Optional[str]) -> None:
        """Log the coprocessor's version once it is up and warn when it differs from the extension's (spec V3). In a
        built zip the two are equal by construction (one build, one VERSION); a mismatch means a development setup
        running another checkout's coprocessor, which is worth a warning, not a refusal."""
        if not version:
            return
        if same_version(version, __version__):
            _logger.info(f"Coprocessor version {version} (matches the extension)")
        else:
            _logger.warning(f"Coprocessor version {version} differs from the extension's {__version__}: "
                            f"a development setup running another checkout's coprocessor?")

    # ---- the main thread -----------------------------------------------------------------------------------

    def _subscribe(self) -> None:
        if self._update_subscription is not None:
            return
        try:
            import omni.kit.app  # noqa: PLC0415 (Kit only)
            self._update_subscription = omni.kit.app.get_app().get_update_event_stream().create_subscription_to_pop(
                self._on_update, name="amt.dtp.ise coprocessor status")
        except Exception as ex:  # noqa: BLE001 (the log and the Management API still carry the state)
            _logger.trace(f"No update subscription for the coprocessor's status display: {ex}")

    def _unsubscribe(self) -> None:
        self._update_subscription = None
        self._play_subscription = None

    def _subscribe_play(self) -> None:
        try:
            import omni.timeline  # noqa: PLC0415 (Kit only)
            self._play_subscription = (
                omni.timeline.get_timeline_interface().get_timeline_event_stream().create_subscription_to_pop_by_type(
                    int(omni.timeline.TimelineEventType.PLAY), self._on_play, name="amt.dtp.ise coprocessor at play"))
        except Exception as ex:  # noqa: BLE001
            _logger.trace(f"No timeline subscription for the coprocessor's warning at Play: {ex}")

    def _on_play(self, event) -> None:
        """Play was pressed: say so, without holding anything, when the coprocessor is not ready. A script that
        needs it then waits (while it is starting) or fails with the reason (installing, failed)."""
        try:
            application = self._application
            if application is None:
                return
            state = application.state
            if state == "ready":
                return
            text = {
                "installing": "the co-processor is still being installed (several minutes); scripts that need it"
                              " will fail until it is ready.",
                "starting": "the co-processor is still starting; scripts that need it wait for it.",
                "failed": "the co-processor is not running; scripts that need it will fail.",
                "stopped": "the co-processor is stopped; scripts that need it will fail.",
            }.get(state)
            if text is None:
                return
            _logger.warning(f"Play was pressed while {text}")
            if self._status_ui is not None:
                self._status_ui.show_warning(f"AMT DTP ISS: Play was pressed while {text}", seconds=6)
        except Exception as ex:  # noqa: BLE001 (never into Kit's event loop)
            _logger.trace(f"The coprocessor's warning at Play failed: {ex}")

    def _on_update(self, event) -> None:
        """Every frame for the life of the service: show what the worker thread recorded. A start that answers
        within two seconds shows nothing; a slower one, and every install, shows a notification until it is ready;
        a failed one, and a coprocessor that was ready and then lost, opens the error window with a Restart
        button. With nothing recorded it returns at once, so it costs a comparison per frame."""
        try:
            with self._change_lock:
                changed = self._changed
            if changed is None:
                return
            state, error, since = changed
            ui = self._status_ui
            if state == "disabled":
                # A notification that goes away by itself is posted only once the application is ready: the
                # extension starts while Isaac Sim is still loading, and it would be gone before anyone could see it
                import omni.kit.app  # noqa: PLC0415 (Kit only)
                if not omni.kit.app.get_app().is_app_ready():
                    return
                if ui is not None:
                    ui.show_warning("AMT DTP ISS: the co-processor is not started, because 'Autostart CoProcessor'"
                                    " is off in the ISE configuration. Features that need it will fail.")
                self._settled(state)
            elif state == "installing":
                if ui is not None:
                    ui.show_progress("AMT DTP ISS: installing the co-processor. This happens once, on the first"
                                     " start, and takes several minutes; Isaac Sim stays usable meanwhile.")
            elif state == "starting":
                if ui is not None and time.monotonic() - since >= 2.0:
                    ui.show_progress("AMT DTP ISS: starting the co-processor. The first start after an install"
                                     " takes longer.")
            elif state == "ready":
                if ui is not None:
                    ui.clear_progress("AMT DTP ISS: the co-processor is ready.")
                self._settled(state)
            elif state == "failed":
                if ui is not None and self._shown_state != "failed":
                    lost = self._application is not None and self._application.lost
                    ui.show_error(
                        "AMT DTP ISS: the co-processor stopped" if lost else "AMT DTP ISS: the co-processor did not start",
                        ("The co-processor was running and has stopped unexpectedly" if lost
                         else "The co-processor could not be started")
                        + ", so the features that need it (workpiece generation, geometry conversion, process"
                          " simulation) are unavailable until it runs again. Its message is below; the Isaac Sim"
                          " log has the details. Restart starts it again.",
                        error or "",
                        on_restart=self.restart)
                self._settled(state)
            elif state == "stopped":
                if ui is not None:
                    ui.clear_progress()
                self._settled(state)
        except Exception as ex:  # noqa: BLE001 (a display problem must not reach Kit's loop)
            _logger.trace(f"The coprocessor's status display failed: {ex}")
            with self._change_lock:
                self._changed = None

    def _settled(self, state: str) -> None:
        self._shown_state = state
        with self._change_lock:
            if self._changed is not None and self._changed[0] == state:
                self._changed = None
