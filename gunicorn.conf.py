# Keep form submissions responsive while two thumbnail requests wait on external storage.
# Threads share the application's memory; extra workers would exceed the small hosting budget.
threads = 4


def post_worker_init(worker):
    """The worker's app is loaded: the rides that wait for Strava and intervals.icu go from its background thread
    (trainer.sending), and timing by tracks writes its streams and counts tracks again from its own (tracking.recount)
    -- here, where only the site runs them, never a migration, a shell or a test."""
    from tracking import recount
    from trainer import sending

    sending.start()
    recount.start()
