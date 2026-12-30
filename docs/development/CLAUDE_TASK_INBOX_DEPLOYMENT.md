# QEP Claude test task inbox

The QEP manual Claude test form writes immutable JSON task snapshots to a local shared inbox. qe-monitor must be configured to read the same directory.

Set QE_COLLABORATION_TASK_INBOX in the QEP service environment to an absolute directory also readable by the qe-monitor service account. The default is the collaboration-tasks/inbox directory beside the configured QE_PROJECT_DATABASE.

The task contains the four required business inputs: repository_url, branch, target_commit_sha, and acceptance_prompt. It also records task_id, created_at, and prompt_sha256. Files are written atomically through a temporary file, fsync, and rename. The API response state queued means only that the file was persisted locally; it does not mean qe-monitor claimed it or Claude started.

Configure filesystem group ownership and permissions explicitly so the QEP process can create files and qe-monitor can read them. Do not make the directory world-writable.