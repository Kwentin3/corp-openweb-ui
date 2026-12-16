# Native web metadata for OpenWebUI 0.14.0

Retains the approved one-file SafeWebBaseLoader adaptation: the same HTTP
response and DOM provide final_source and resolved anchor links in Document
metadata. Native text/title/description/language, transport, SSRF, redirects,
headers, SSL and timeouts remain unchanged. The PDF probe prerequisite is native.

The manifest and source/patch/candidate hashes pin the exact input/result.
Only the synchronous loader path is changed; the existing Research projection
still validates URLs and applies its destination bound. No extra request, parser,
cache or storage is added. Image and ordinary-user qualification remain required.

Remove when a qualified upstream loader exposes equivalent same-response final
URL and DOM link metadata through native Documents.
