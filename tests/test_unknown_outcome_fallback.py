"""An uncertain provider outcome must be recovered, never replaced by a fallback."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from vp.contracts.base import Capability
from vp.failures import FailureType, PipelineFailure
from vp.pipeline import OfflinePipeline


@pytest.mark.parametrize("unknown", [True, False])
def test_unknown_attempt_does_not_fall_back(unknown):
    pipe = object.__new__(OfflinePipeline)
    pipe.resolved_bindings = {
        "avatar": {"adapter": "primary", "fallbacks": [{"adapter": "fallback"}], "max_repairs": 2}
    }
    failure = (
        PipelineFailure(FailureType.UNKNOWN_OUTCOME, "Recover recorded identity")
        if unknown
        else RuntimeError("Known failure")
    )
    pipe.runner = Mock()
    pipe.runner.execute.side_effect = [failure, (None, "fallback result")]
    request = SimpleNamespace(capability=Capability.AVATAR, params={})
    context = SimpleNamespace(stage="avatar")
    if unknown:
        with pytest.raises(PipelineFailure) as error:
            pipe._run(context, request=request, result_type=object)
        assert error.value.failure_type == FailureType.UNKNOWN_OUTCOME
        assert pipe.runner.execute.call_count == 1
    else:
        assert pipe._run(context, request=request, result_type=object) == "fallback result"
        assert pipe.runner.execute.call_count == 2
