# Reporting a security issue

Email the maintainer privately at [sundararaj@mayushkatech.com](mailto:sundararaj@mayushkatech.com). Use this channel for suspected vulnerabilities, including unintended file access, network requests during conversion, disclosure of another document or execution of document content. Keep the details out of public issues and pull requests.

Include the AIDocPrep version or commit, OS, Python version, affected reader or HTTP route, relevant optional tools, expected behavior and impact. Describe the smallest steps that demonstrate the problem using invented data. A description alone is fine if you cannot safely reproduce it.

**Keep private documents local.** Omit originals, extracted text, exports, screenshots, full logs, credentials, personal filenames and paths, even in email. The [contributor guide](CONTRIBUTING.md) shows how to report an ordinary conversion bug with synthetic input.

## Scope and safe use

The current 0.3.0 beta covers the Python SDK, CLI, setup helpers, single-user workspace and local container configuration. Include the dependency version if an issue involves an external reader.

- Keep the workspace on `127.0.0.1`. It has no user authentication or tenant isolation. Do not expose it through a public proxy or tunnel.
- Readers can invoke local programs and use temporary files. Use a trusted runtime directory and isolate unfamiliar files from private data. File size and nesting limits do not provide a sandbox.
- Treat converted content as untrusted. Exports can include hidden text, revisions, comments, links and attachments. Review them before sharing or passing them to another system. Request logs can include filenames.
