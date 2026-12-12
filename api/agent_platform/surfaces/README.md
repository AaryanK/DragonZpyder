# Surface declarations

Server-owned presentation capability registration. `registry.py` validates names, product and modality, and binds only the selected surface; `web.py` owns the bounded Web GenUI contract; `__init__.py` registers supported surfaces. Tool factories load model-runtime dependencies only when a selected harness needs them, so ordinary identity and HTTP ingress can recognize surface names without LangChain.

A surface marker never grants authorization or execution authority. Android registration intentionally has no tools until native capabilities are qualified. Third-party requests receive no first-party surface tools. See the Surface tests and authenticated browser acceptance gates.
