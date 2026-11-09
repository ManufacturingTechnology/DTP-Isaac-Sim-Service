from typing import Optional

from isaacsim.util.debug_draw import _debug_draw
import omni
import omni.usd
import pxr
import pxr.Usd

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

    @property
    def application(self) -> Optional[CoProcessorApplication]:
        return self._application
        
    def _service_start(self):
        if ConfigurationService().configuration.autostart_coprocessor:
            self._application = CoProcessorApplication()
            self._application.start()
            self._log_version()
    
    def _log_version(self) -> None:
        """Log the coprocessor's version once it is up and warn when it differs from the extension's (spec V3). In a
        built zip the two are equal by construction (one build, one VERSION); a mismatch means a development setup
        running another checkout's coprocessor, which is worth a warning, not a refusal."""
        version = self._application.version() if self._application is not None else None
        if version is None:
            return
        if same_version(version, __version__):
            _logger.info(f"Coprocessor version {version} (matches the extension)")
        else:
            _logger.warning(f"Coprocessor version {version} differs from the extension's {__version__}: "
                            f"a development setup running another checkout's coprocessor?")

    def _service_stop(self):
        if self._application is not None:
            self._application.stop()
            self._application = None

        self._singleton = None
        self._singleton_intialized = False
