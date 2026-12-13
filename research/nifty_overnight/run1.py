import pandas as pd
from harness import Days, report
import strategies as S
m = pd.read_pickle("nifty_1min.pkl")
D = Days(m)
print("days", len(D.dates), D.dates[0].date(), D.dates[-1].date())
report("ORB15 opp-stop EOD", S.orb(D, 15))
report("ORB30 opp-stop EOD", S.orb(D, 30, last_entry=90))
report("ORB15 mid-stop EOD", S.orb(D, 15, stop_mode="mid"))
report("ORB15 opp-stop 2R", S.orb(D, 15, target_r=2))
report("First 5m candle, 10R", S.first_candle(D, 5))
report("First 15m candle, 10R", S.first_candle(D, 15))
report("Noise area k=1 (trail band+avg)", S.noise_area(D))
report("Noise area k=1 band only", S.noise_area(D, vwap_trail=False))
report("First half hour -> last 30m", S.first_half_hour(D))
report("Gap fade 0.3-1.5%", S.gap_fade(D))
