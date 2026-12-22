"""Native budget scope availability and failure presentation.

Configure ``litellm_settings.callbacks: ["budget_errors.handler"]``. Native
authentication, common checks and reservation remain the only budget owners.
This exact 1.105.1 failure-hook path reuses the original BudgetExceededError
after callbacks return None, preserving its status and budget_exceeded type.
The exact native blocked-key exception also keeps the native 401/auth_error path.
"""

from datetime import datetime
from functools import lru_cache
import math

from fastapi import HTTPException
from litellm import BudgetExceededError
from litellm.integrations.custom_logger import CustomLogger


USER_MESSAGE = ("Недостаточно общего бюджета для этого запроса. Уменьшите запрос "
                "или обратитесь к администратору для изменения лимита.")
MODEL_MESSAGE = ("Недостаточно бюджета этой модели для запроса. Уменьшите запрос, "
                 "выберите другую разрешённую модель или обратитесь к администратору.")
GENERIC_MESSAGE = ("Недостаточно бюджета для этого запроса. Уменьшите запрос "
                   "или обратитесь к администратору.")
BLOCKED_MESSAGE = "Доступ заблокирован. Обратитесь к администратору."
_NATIVE_BLOCKED_MESSAGE = "Key is blocked. Update via `/key/unblock` if you're an admin."


@lru_cache(maxsize=1)
def _assignment_matcher():
    # Preserve native config-file loading order and the shared contract owner.
    from litellm.proxy.types_utils.utils import get_instance_fn

    return get_instance_fn("employee_budget_assignment.assignment_matches", config_file_path=__file__)


def _canonical_model_key(error: BudgetExceededError, identity: object) -> bool:
    user_id = getattr(identity, "user_id", None)
    models = getattr(identity, "models", None)
    if not (isinstance(user_id, str) and user_id
            and isinstance(models, list) and len(models) == 1
            and isinstance(models[0], str) and models[0]
            and isinstance(error.entity_id, str) and error.entity_id
            and error.entity_id == getattr(identity, "token", None)):
        return False
    try:
        return _assignment_matcher()(identity, user_id, models[0])
    except Exception:
        # Presentation must remain safe if the optional assignment owner cannot
        # load or its representation is invalid. Native denial still propagates.
        return False


class BudgetErrors(CustomLogger):
    async def async_pre_call_hook(self, user_api_key_dict, cache, data, call_type):
        # Custom auth writes this marker on the server-owned identity. Native
        # common checks then carry the user row into the request-scoped snapshot.
        # Check availability here, before dispatch. Scalar admission, reservation
        # and settlement remain entirely native.
        scope = (getattr(user_api_key_dict, "metadata", None) or {}).get(
            "owui_budget_required_user_scope")
        if scope is None:
            return None
        snapshot = user_api_key_dict.user_budget_snapshot
        if (snapshot is not None and isinstance(scope, dict) and scope.get("payer_id") == user_api_key_dict.user_id):
            cap = snapshot.max_budget
            if cap is None and scope.get("unlimited") is True and scope.get("service") is False:
                return None
            if (cap is not None and math.isfinite(cap) and cap >= 0
                    and isinstance(snapshot.budget_reset_at, datetime)):
                # A native reset can leave a tiny negative float residue.
                # Native common checks compare spend against cap, and native
                # reservations exclude zero caps. Zero must still deny here.
                if cap == 0:
                    raise BudgetExceededError(current_cost=0, max_budget=0, message=USER_MESSAGE,
                                              entity_type="user", entity_id=user_api_key_dict.user_id)
                return None
        raise HTTPException(status_code=503, detail="Бюджет сотрудника недоступен. Обратитесь к администратору.")

    async def async_post_call_failure_hook(
        self, request_data: dict, original_exception: Exception,
        user_api_key_dict: object, traceback_str: str | None = None,
    ) -> None:
        if type(original_exception) is Exception and original_exception.args == (_NATIVE_BLOCKED_MESSAGE,):
            original_exception.args = (BLOCKED_MESSAGE,)
            return None
        if not isinstance(original_exception, BudgetExceededError):
            return None
        if original_exception.entity_type == "user":
            message = USER_MESSAGE
        elif original_exception.entity_type == "key":
            scope = (getattr(user_api_key_dict, "metadata", None) or {}).get(
                "owui_budget_required_user_scope")
            personal = isinstance(scope, dict) and scope.get("service") is False
            message = (MODEL_MESSAGE if not personal and _canonical_model_key(original_exception, user_api_key_dict)
                       else GENERIC_MESSAGE)
        else:
            return None
        original_exception.message = message
        original_exception.args = (message,)
        return None


handler = BudgetErrors()
