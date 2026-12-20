"""Nautilus 2.x candidate: run isolated bar event-order audit; NO native orders.
Native integration must be version locked and tested before enablement.
"""
def audit(ds):
    from decimal import Decimal
    from nautilus_trader.backtest import BacktestEngine
    from nautilus_trader.config import BacktestEngineConfig, StrategyConfig
    from nautilus_trader.model import (AssetClass, FuturesContract, InstrumentId, Symbol,
        Price, Quantity, Currency, Venue, Money, AccountType, OmsType, BarType, Bar)
    from nautilus_trader.trading import Strategy
    from datetime import datetime,timezone
    def ns(dt):
        d=dt.astimezone(timezone.utc)-datetime(1970,1,1,tzinfo=timezone.utc)
        return (d.days*86400+d.seconds)*10**9+d.microseconds*1000
    iid=InstrumentId.from_str(ds.contract+".SIM")
    twn=Currency.from_str("TWD")
    instrument=FuturesContract(instrument_id=iid,raw_symbol=Symbol(ds.contract),
        asset_class=AssetClass.INDEX,exchange="TAIFEX",underlying="TAIEX",
        activation_ns=ns(ds.activation),expiration_ns=ns(ds.expiry),currency=twn,
        price_precision=0,price_increment=Price.from_str("1"),
        multiplier=Quantity.from_int(10),lot_size=Quantity.from_int(1),ts_event=0,ts_init=0)
    bt=BarType.from_str(ds.contract+".SIM-"+str(ds.bar_minutes)+"-MINUTE-LAST-EXTERNAL")
    bars=[Bar(bar_type=bt,open=Price.from_str(str(b.o)),high=Price.from_str(str(b.h)),
        low=Price.from_str(str(b.l)),close=Price.from_str(str(b.c)),
        volume=Quantity.from_int(b.v),ts_event=ns(b.end),ts_init=ns(b.end)) for b in ds.bars]
    observed=[]
    class ObserveConfig(StrategyConfig):
        def __init__(self):
            super().__init__()
            self.bar_type=bt
    class Observe(Strategy):
        def on_start(self):
            self.subscribe_bars(self.config.bar_type)
        def on_bar(self,bar):
            observed.append(int(bar.ts_event))
    engine=BacktestEngine(config=BacktestEngineConfig())
    try:
        engine.add_venue(venue=Venue("SIM"),oms_type=OmsType.NETTING,account_type=AccountType.MARGIN,
            starting_balances=[Money(1000000,twn)],base_currency=twn,default_leverage=Decimal(1))
        engine.add_instrument(instrument); engine.add_data(bars); engine.add_strategy(Observe(ObserveConfig()))
        engine.run()
        if observed!=[ns(b.end) for b in ds.bars]: raise RuntimeError("native replay parity failure")
        return dict(engine="nautilus_native_bar_observer",bar_count=len(observed),status="event_order_match",fills="not_tested",live_orders=False)
    finally:
        engine.dispose()
