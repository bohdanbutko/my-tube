class QueueUnavailable(Exception):
    """The queue of jobs did not take the job. Not the fault of the event: it is delivered again."""
