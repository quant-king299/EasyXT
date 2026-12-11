"""Daily-close metrics; 252 sessions/year, rf=0, sample stdev (ddof=1)."""
import math


def daily_metrics(initial, equities, benchmarks):
    if initial <= 0 or not equities or len(benchmarks) != len(equities) + 1:
        raise ValueError('Require positive initial equity and n+1 benchmark closes')
    if any(not math.isfinite(float(x)) or x <= 0 for x in [initial]+list(equities)+list(benchmarks)):
        raise ValueError('Invalid equity or benchmark value')
    levels = [initial] + list(equities)
    returns = [b/a-1 for a,b in zip(levels,levels[1:])]
    bench = [b/a-1 for a,b in zip(benchmarks,benchmarks[1:])]
    n=len(returns)
    mean=lambda x:sum(x)/len(x)
    def stdev(x):
        return math.sqrt(sum((v-mean(x))**2 for v in x)/(len(x)-1)) if len(x)>1 else None
    vol=stdev(returns); active=[a-b for a,b in zip(returns,bench)];te=stdev(active)
    peak=initial;drawdown=0.0
    for value in equities:
        peak=max(peak,value);drawdown=max(drawdown,1-value/peak)
    downside=math.sqrt(sum(min(v,0)**2 for v in returns)/n)
    beta=None
    if n>1:
        denominator=sum((v-mean(bench))**2 for v in bench)
        if denominator>0:
            beta=sum((a-mean(returns))*(b-mean(bench)) for a,b in zip(returns,bench))/denominator
    def annual(ratio):
        try:return math.expm1(math.log(ratio)*252/n)
        except OverflowError:return None
    return dict(samples=n,unit_nav=equities[-1]/initial,
                benchmark_nav=benchmarks[-1]/benchmarks[0],
                downside_variance_daily=downside**2,
                downside_variance_annual=252*downside**2,
                downside_target_daily=0.0,
                total_return=equities[-1]/initial-1,
                annual_return=annual(equities[-1]/initial),
                benchmark_return=benchmarks[-1]/benchmarks[0]-1,
                benchmark_annual_return=annual(benchmarks[-1]/benchmarks[0]),
                max_drawdown=drawdown,annual_volatility=vol*math.sqrt(252) if vol is not None else None,
                sharpe=mean(returns)/vol*math.sqrt(252) if vol else None,
                sortino=mean(returns)/downside*math.sqrt(252) if downside and n>1 else None,
                tracking_error=te*math.sqrt(252) if te is not None else None,
                information_ratio=mean(active)/te*math.sqrt(252) if te else None,
                beta=beta,alpha_arithmetic_annual=(mean(returns)-beta*mean(bench))*252 if beta is not None else None,
                annual_sessions=252,risk_free_annual=0.0,stdev_ddof=1,
                drawdown_sampling='daily close plus initial equity',
                warning='short sample; annualized metrics are unstable' if n<20 else None)
