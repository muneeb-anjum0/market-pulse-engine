import asyncio
from services.scraper.fetcher import isolated_poll


def test_feed_failure_does_not_cancel_successful_feed():
    async def poll(source,url):
        if source=='blocked':
            raise RuntimeError('upstream unavailable')
        return 4
    async def run():
        return await asyncio.gather(isolated_poll(poll,'blocked','https://example.com/bad'),isolated_poll(poll,'ok','https://example.com/good'))
    assert asyncio.run(run())==[None,4]

def test_slow_feed_hits_deadline_without_holding_results():
    async def poll(source,url):
        if source=='slow': await asyncio.sleep(5)
        return 3
    async def run():
        return await asyncio.gather(isolated_poll(poll,'slow','https://example.com/slow',timeout=.01),isolated_poll(poll,'ok','https://example.com/fast',timeout=.01))
    assert asyncio.run(run())==[None,3]
