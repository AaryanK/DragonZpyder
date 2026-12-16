"""Observe the existing LangChain admission counters without changing limits.

The telemetry scope retains a high-water mark of individual invocations, never
a sum across specialists. Tool run counters include blocked attempts where the
upstream limiter counts them; they are not evidence of external dispatch.
"""
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langchain.agents.middleware.types import hook_config


def _observe(telemetry,scope,metric,value):
    if telemetry is not None and hasattr(telemetry,"record_scoped_consumption"):
        telemetry.record_scoped_consumption(scope,metric,value)


def _hit(telemetry,scope,metric,configured,consumed,terminating):
    if telemetry is not None and hasattr(telemetry,"record_limit_hit"):
        telemetry.record_limit_hit(scope,metric,configured,consumed,terminating=terminating)


class ObservedModelCallLimitMiddleware(ModelCallLimitMiddleware):
    def __init__(self,telemetry,scope,**kwargs):
        super().__init__(**kwargs)
        self._telemetry=telemetry
        self._scope=scope

    @property
    def name(self):
        return "ModelCallLimitMiddleware"

    @hook_config(can_jump_to=["end"])
    def before_model(self,state,runtime):
        try:
            result=super().before_model(state,runtime)
        except Exception as error:
            if type(error).__name__=="ModelCallLimitExceededError":
                _hit(self._telemetry,self._scope,"model_calls",getattr(error,"run_limit",None),
                     getattr(error,"run_count",None),True)
            raise
        return result

    @hook_config(can_jump_to=["end"])
    async def abefore_model(self,state,runtime):
        return self.before_model(state,runtime)

    def after_model(self,state,runtime):
        result=super().after_model(state,runtime)
        if isinstance(result,dict):
            _observe(self._telemetry,self._scope,"model_calls",result.get("run_model_call_count"))
        return result

    async def aafter_model(self,state,runtime):
        return self.after_model(state,runtime)


class ObservedToolCallLimitMiddleware(ToolCallLimitMiddleware):
    def __init__(self,telemetry,scope,**kwargs):
        super().__init__(**kwargs)
        self._telemetry=telemetry
        self._scope=scope
        self._metric="delegations" if self.tool_name=="task" else str(self.tool_name)+"_calls"

    @property
    def name(self):
        return "ToolCallLimitMiddleware"+("["+self.tool_name+"]" if self.tool_name else "")

    @hook_config(can_jump_to=["end"])
    def after_model(self,state,runtime):
        try:
            result=super().after_model(state,runtime)
        except Exception as error:
            if type(error).__name__=="ToolCallLimitExceededError":
                _hit(self._telemetry,self._scope,self._metric,getattr(error,"run_limit",None),
                     getattr(error,"run_count",None),True)
            raise
        if isinstance(result,dict):
            counts=result.get("run_tool_call_count",{})
            count=counts.get(self.tool_name or "__all__") if isinstance(counts,dict) else None
            _observe(self._telemetry,self._scope,self._metric,count)
            if type(count) is int and type(self.run_limit) is int and count>self.run_limit:
                _hit(self._telemetry,self._scope,self._metric,self.run_limit,count,
                     self.exit_behavior=="end")
        return result

    @hook_config(can_jump_to=["end"])
    async def aafter_model(self,state,runtime):
        return self.after_model(state,runtime)
