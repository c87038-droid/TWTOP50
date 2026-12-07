import unittest
from datetime import date,timedelta,datetime
from unittest.mock import patch
import stock_signals as s

def bars(prices):
 return [dict(day=date(2024,1,1)+timedelta(days=i),open=float(p),high=float(p),low=float(p),close=float(p),volume=100.) for i,p in enumerate(prices)]

class SignalsTests(unittest.TestCase):
 def test_bull_and_warmup(self):
  f=s.features(bars(range(1,251)))
  self.assertIsNone(f[238]['bull']);self.assertTrue(f[-1]['bull'])
 def test_cross_is_event(self):
  b=bars([100]*240+[101,102]);f=s.features(b)
  self.assertTrue(f[240]['break240']);self.assertFalse(f[241]['break240'])
 def test_insufficient_cross(self):
  self.assertIsNone(s.features(bars([100]*240))[-1]['break240'])
 def test_volume_excludes_current(self):
  b=bars([100]*21);b[-1]['volume']=200
  f=s.features(b)[-1];self.assertEqual(f['volume_ratio'],2);self.assertTrue(f['volume']);self.assertEqual(f['volume_shares'],200)
 def test_missing_volume(self):
  b=bars([100]*21);b[4]['volume']=None
  self.assertIsNone(s.features(b)[-1]['volume'])
 def test_institutions_missing_not_zero(self):
  ds=[date(2024,1,i) for i in range(1,4)]
  r={('上市',d):{'2330':{'total':10}} for d in ds}
  self.assertTrue(s.institutional_signal(r,'上市','2330',ds,3,'total'))
  del r[('上市',ds[1])];self.assertIsNone(s.institutional_signal(r,'上市','2330',ds,3,'total'))
 def test_report_wrong_date(self):
  with self.assertRaises(ValueError):s.parse_institutions({'date':'20240101'},date(2024,1,2))
 def test_report_fields(self):
  p={'date':'20240102','fields':['證券代號','外陸資買賣超股數(不含外資自營商)','投信買賣超股數','自營商買賣超股數','三大法人買賣超股數'],'data':[['2330','1,000','20','-10','1,010']]}
  self.assertEqual(s.parse_institutions(p,date(2024,1,2))['2330']['total'],1010)
 def test_next_open_no_same_day(self):
  b=bars([100]*60+[110,120,90,80]);b[61]['open']=115;b[63]['open']=85
  r=s.backtest(b,b[60]['day'],b[-1]['day'],['break60'],20,cash=10000,fee=0,tax=0,slip=0)
  t=r['trades'][0];self.assertEqual(t['買進日'],b[61]['day']);self.assertEqual(t['買價'],115);self.assertEqual(t['賣出日'],b[63]['day']);self.assertEqual(t['賣價'],85)
 def test_costs(self):
  b=bars([100]*60+[110,120,90,80]);r=s.backtest(b,b[60]['day'],b[-1]['day'],['break60'],20,cash=10000,fee=.01,tax=.03,slip=.02)
  t=r['trades'][0];q=int(10000/(120*1.02*1.01));expected=q*(80*.98*.96-120*1.02*1.01)
  self.assertAlmostEqual(t['淨損益'],expected)
 def test_last_signal_not_filled(self):
  b=bars([100]*60+[110]);r=s.backtest(b,b[60]['day'],b[-1]['day'],['break60'])
  self.assertEqual(r['trades'],[]);self.assertIsNone(r['open_position']);self.assertIsNotNone(r['pending'])
 def test_missing_open_cancel(self):
  b=bars([100]*60+[110,120,125]);b[61]['open']=None
  r=s.backtest(b,b[60]['day'],b[-1]['day'],['break60']);self.assertIsNone(r['open_position'])
 def test_no_future_leak(self):
  b=bars([100]*60+[110,120,90,80]);r=s.backtest(b,b[60]['day'],b[61]['day'],['break60'])
  b[-1]['close']=99999;r2=s.backtest(b,b[60]['day'],b[61]['day'],['break60']);self.assertEqual(r,r2)
 def test_end_position_and_drawdown(self):
  b=bars([100]*60+[110,120,115]);r=s.backtest(b,b[60]['day'],b[-1]['day'],['break60'],fee=0,tax=0,slip=0)
  self.assertIsNotNone(r['open_position']);self.assertEqual(r['trades'],[]);self.assertLess(r['drawdown_pct'],0)
 def test_csv_duplicate_and_total(self):
  raw='date,market,code,foreign,trust,dealer,total\n2024-01-01,上市,2330,10,2,3,15\n'
  self.assertTrue(s.read_institution_csv(raw.encode()))
  with self.assertRaises(ValueError):s.read_institution_csv((raw+raw.splitlines()[1]+'\n').encode())
 def test_parser_cutoff_and_missing_open(self):
  ds=[date(2024,1,1),date(2024,1,2)]
  payload={'chart':{'result':[{'meta':{'exchangeTimezoneName':'Asia/Taipei'},'timestamp':[int(datetime.combine(d,datetime.min.time(),s.md.TW).timestamp()) for d in ds],'indicators':{'quote':[{'open':[None,2],'high':[1,2],'low':[1,2],'close':[1,2],'volume':[100,100]}]}}]}}
  parsed=s.parse_bars(payload,ds[0]);self.assertEqual(len(parsed),1);self.assertIsNone(parsed[0]['open'])
 def test_unknown_excluded_and_logic(self):
  self.assertFalse(s.match({'bull':None,'volume':True},['bull','volume']))
  self.assertTrue(s.match({'bull':None,'volume':True},['bull','volume'],'任一符合'))


class AdditionalTests(unittest.TestCase):
 def test_tpex_repeated_headers(self):
  fields=['代號','名稱']+['買進股數','賣出股數','買賣超股數']*7+['三大法人買賣超股數合計']
  row=['6488','測試']+[0]*21+[30]
  row[4]=10;row[13]=5;row[22]=15
  p={'reportDate':'115/12/04','tables':[{'fields':fields,'data':[row]}]}
  r=s.parse_institutions(p,date(2026,12,4))
  self.assertEqual(r['6488'],dict(foreign=10.,trust=5.,dealer=15.,total=30.))
 def test_tpex_bad_layout_rejected(self):
  p={'date':'20261204','fields':['代號','名稱']+['wrong']*22,'data':[['6488']*24]}
  with self.assertRaises(ValueError):s.parse_institutions(p,date(2026,12,4))
 def test_no_volume_no_fill(self):
  b=bars([100]*60+[110,120]);b[-1]['volume']=0
  r=s.backtest(b,b[60]['day'],b[-1]['day'],['break60']);self.assertIsNone(r['open_position'])
 def test_no_rows_and_bad_parameters(self):
  b=bars([100]*60)
  with self.assertRaises(ValueError):s.backtest(b,date(2030,1,1),date(2030,2,1),['bull'])
  with self.assertRaises(ValueError):s.backtest(b,b[0]['day'],b[-1]['day'],['institution'])

if __name__=='__main__':unittest.main()
