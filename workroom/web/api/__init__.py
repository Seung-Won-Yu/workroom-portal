"""React 화면이 쓰는 JSON API."""
from workroom.web.api.accounts import AccountsApiMixin
from workroom.web.api.actions import ActionsApiMixin
from workroom.web.api.admin import AdminApiMixin
from workroom.web.api.agent import AgentApiMixin
from workroom.web.api.base import ApiBaseMixin
from workroom.web.api.files import FilesApiMixin


class PortalApiMixin(ApiBaseMixin, FilesApiMixin, ActionsApiMixin, AgentApiMixin, AccountsApiMixin, AdminApiMixin):
    pass
