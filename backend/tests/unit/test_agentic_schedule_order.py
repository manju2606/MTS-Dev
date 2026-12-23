from app.services import agentic_scheduler as sched


def _job(job_id):
    return next(j for j in sched.AGENT_JOBS if j["id"] == job_id)


def test_forecast_refresh_runs_on_trading_days_before_post_market():
    refresh = _job("agentic_forecast_refresh")
    post = _job("agentic_post_market")
    assert refresh["trigger"]["day_of_week"] == "mon-fri"
    assert (refresh["trigger"]["hour"], refresh["trigger"]["minute"]) == (15, 20)
    assert (post["trigger"]["hour"], post["trigger"]["minute"]) == (15, 40)
    assert (
        refresh["trigger"]["hour"] * 60 + refresh["trigger"]["minute"]
        < post["trigger"]["hour"] * 60 + post["trigger"]["minute"]
    )
