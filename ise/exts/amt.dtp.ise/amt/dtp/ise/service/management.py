from typing import Optional

from ..management.core import ManagementApi
from ..management.routers import routers
from .core import Service
from .subscription import SubscriptionService, SubscriptionSet
from amt.dtp.iss.logging import _logger
#from .logging import _logger


class ManagementService(Service):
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

        self._api: Optional[ManagementApi] = None

    def _service_start(self) -> None:
        if self._api is not None:
            raise Exception("_api is not None. Can not start ManagementService.")
        self._api = ManagementApi()
        for router in routers:
            self._api.add_router(router)
        self._api.start()

    def _service_stop(self) -> None:
        if self._api is not None:
            self._api.stop()
            self._api = None

        self._singleton = None
        self._singleton_intialized = False
