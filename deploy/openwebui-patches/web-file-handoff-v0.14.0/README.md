# Native web document/user handoff for OpenWebUI 0.14.0

The HTTP-header/SSL PDF probe fix is native in this release. Retains only the
approved actor-bound binary document handoff to native upload_file_handler and
Files processing. The existing transport, parsers, storage, OCR, ACL and user
file lifecycle keep ownership. Returned text is read from completed Files.

Audio/video/image and callers without a user retain native temporary extraction.
There is no URL cache, retry, new parser or automatic chat attachment. Cancellation
still waits for the existing download/processing owner before closing its file.

manifest.json and files-user.patch pin the two exact files. Existing handoff
tests pass on the tagged bodies; native image/user qualification is separate.
Remove when qualified upstream supplies equivalent persistent Files/user and
completed extraction behavior.
