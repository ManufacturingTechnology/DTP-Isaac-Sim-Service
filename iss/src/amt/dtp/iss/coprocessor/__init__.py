"""The coprocessor as a process: `_launcher` (private, ADR-0049: only the extension
launches it; here to be tested) starts and supervises it from an application folder (the development
venv, a platform bundle, or a first-start install). Its HTTP client is `amt.dtp.iss.client.coprocessor`; the
coprocessor itself is the separate `amt-dtp-iscp` distribution, which never imports this domain."""
