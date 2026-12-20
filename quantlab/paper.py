"""OHLC-only conservative paper ledger. Not exchange/broker execution or margin advice."""
from dataclasses import asdict
from .strategy import reference_signals,vectorbt_signals
MULTIPLIER=10
def run(bars,s,r,provider="reference",*,cursor=None,controls=()):
    if not bars: raise ValueError("empty split")
    if provider not in ("reference","vectorbt"): raise ValueError("unknown provider")
    total=len(bars)
    if cursor is None: cursor=total
    if type(cursor) is not int or not 0<=cursor<=total: raise ValueError("invalid cursor")
    # Only the already visible prefix is passed to indicators. Session boundaries are calendar metadata.
    visible=bars[:cursor]
    sig=(reference_signals if provider=="reference" else vectorbt_signals)(visible,s)
    timeline={}
    for at,action in controls:
        if type(at) is not int or not 0<=at<=cursor or action not in ("STOP_NEW","RESUME","FLATTEN_HALT"): raise ValueError("control")
        timeline.setdefault(at,[]).append(action)
    manual_stop=False; halted=False
    for action in timeline.get(0,[]):
        if action=="FLATTEN_HALT": halted=True
        else: manual_stop=action=="STOP_NEW"
    pnl=0; position=0; entry=0; entry_t=None; entry_signal_t=None
    trades=[]; equity=[]; marks=[]; peak=r.capital; max_dd=0; pending=0; last_key=None
    costs=r.fee_per_side+r.tax_per_side
    def close(b,price,why):
        nonlocal position,pnl,entry
        fill=price-position*r.slip_points
        if fill<=0: raise ValueError("invalid simulated fill")
        net=(fill-entry)*position*MULTIPLIER-2*costs
        pnl+=net
        trades.append(dict(entry_bar_end=entry_t,signal_bar_end=entry_signal_t,exit_bar_end=b.end.isoformat(),direction="long" if position==1 else "short",entry_price=entry,exit_price=fill,net_twd=net,reason=why))
        position=0
    for i,b in enumerate(visible):
        if halted: break
        if b.group!=last_key:
            if position: raise RuntimeError("unexpected open position across sessions")
            pending=0; session_start=pnl; locked=False; last_key=b.group
        last=(i==len(bars)-1 or bars[i+1].group!=b.group)
        # Previous completed bar determines next open actions. No new entry in final bar.
        if position and pending!=position:
            # Stop gaps take precedence; raw open is worst executable price after gap.
            stop=entry-position*s.stop_points
            stop_gap=(position==1 and b.o<=stop) or (position==-1 and b.o>=stop)
            close(b,b.o,"gap_stop" if stop_gap else "signal_exit")
        if pnl-session_start<=-r.max_session_loss: locked=True
        # Stop new positions if illustrative margin is not covered.
        if not position and pending and not last and not locked and not manual_stop and r.capital+pnl>=r.paper_margin+costs:
            position=pending; entry=b.o+position*r.slip_points
            if entry<=0: raise ValueError("invalid simulated entry")
            entry_t=b.end.isoformat() # identifies fill bar, not exact intra-bar timestamp
            entry_signal_t=bars[i-1].end.isoformat()
        if position:
            stop=entry-position*s.stop_points; target=entry+position*s.target_points
            hit_stop=b.l<=stop if position==1 else b.h>=stop
            hit_target=b.h>=target if position==1 else b.l<=target
            if hit_stop:
                price=min(b.o,stop) if position==1 else max(b.o,stop)
                close(b,price,"both_hit_stop_first" if hit_target else "stop")
            elif hit_target:
                # Do not give favorable gap improvement; OHLC cannot prove fill.
                close(b,target,"target_assumed")
            elif last: close(b,b.c,"session_end_assumed")
        if pnl-session_start<=-r.max_session_loss: locked=True
        for action in timeline.get(i+1,[]):
            if action=="FLATTEN_HALT":
                if position: close(b,b.c,"manual_halt_assumed")
                halted=True; manual_stop=True
            elif action=="STOP_NEW": manual_stop=True
            elif action=="RESUME": manual_stop=False
        unreal=(b.c-entry)*position*MULTIPLIER-2*costs-r.slip_points*MULTIPLIER if position else 0
        val=r.capital+pnl+unreal
        peak=max(peak,val); max_dd=max(max_dd,peak-val)
        equity.append(val); marks.append(b.end.isoformat())
        pending=sig[i] if not locked else 0
    winners=sum(t["net_twd"]>0 for t in trades)
    wins=sum(max(t["net_twd"],0) for t in trades); losses=-sum(min(t["net_twd"],0) for t in trades)
    return dict(signal_engine=provider,execution_engine="reference_ohlc_paper",fill_model="previous close signal -> next open; both hit stop first; target assumed; session close assumed",net_twd=pnl,max_drawdown_twd=max_dd,trade_count=len(trades),win_rate=winners/len(trades) if trades else None,profit_factor=wins/losses if losses else None,equity=equity,timestamps=marks,trades=trades,open_position=position,entry_price=entry if position else None,manual_stop=manual_stop,halted=halted)
def summary(x):
    return {k:v for k,v in x.items() if k not in ("trades","equity","timestamps")}
