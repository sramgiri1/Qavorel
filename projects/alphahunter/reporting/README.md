# Qavorel Reporting Copy Helpers

This package contains presentation-only helpers for turning internal Qavorel
signals, flags, and diagnostics into concise end-user report copy.

Migration note: internal imports still use `projects.alphahunter` during the Qavorel transition.

The helpers do not change scanner scores, directional signals, technical
indicators, technical performance tracking, provider logic, or raw JSON output.
They are used by HTML, text, and Markdown renderers to make visible reports
scannable while preserving raw fields for downstream analysis.
