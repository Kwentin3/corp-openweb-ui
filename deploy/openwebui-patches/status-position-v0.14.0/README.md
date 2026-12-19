# Status placement for OpenWebUI 0.14.0

Retains the approved optional status.position=after_content projection in the
native ResponseMessage component. Other status entries keep the native position;
the answer, history and feature permission remain native. No status owner or
second renderer is added.

manifest.json/status.patch pin the exact source and result. Existing installer
and frontend projection checks pass; native build/browser acceptance is separate.
Remove after a qualified release supports the same optional native placement.
