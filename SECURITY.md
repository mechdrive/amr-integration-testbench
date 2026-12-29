# Security scope

Use synthetic inputs on an isolated development machine. The test server accepts the first loopback client without authentication. Run one test at a time on a trusted host. Never expose the port, connect to production equipment or use the results to authorise physical motion.

Treat traces as local test inputs. Checks are not tamper verification. Review artifacts before sharing. Report concerns privately to the maintainer rather than posting sensitive information in an issue.

The dashboard accepts same-origin loopback requests. Run it only on a trusted machine. The soft-PLC example writes to registers 0–11 at 127.0.0.1:15021. Use only with a dedicated synthetic runtime and no port forwarding. The native adapter launches a supplied executable. Only use a trusted controller you have built and reviewed.
