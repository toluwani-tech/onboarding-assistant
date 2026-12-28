# Local stand-ins

Windows Smart App Control can block unsigned files inside `jiter` and `meteorjson`, which the Claude library needs.
These plain-Python versions offer the few functions it calls, so Windows' protection can stay on.
They are used only when the real packages fail to import.
