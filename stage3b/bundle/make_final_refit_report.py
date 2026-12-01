"""Create the plain-language final-development model and forecast handover."""
import os,json,html
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.environ['MPLCONFIGDIR']=str(ROOT/'work_tmp/matplotlib')
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,Image
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.pagesizes import A4
from pypdf import PdfReader
RUN=ROOT/'runs/final_refit_v1';DEMO=RUN/'demonstrations/endpoint_forecast'

def main():
 v=json.loads((RUN/'verification_report.json').read_text());assert v['status']=='passed'
 manifest=json.loads((RUN/'manifest.json').read_text());selection=json.loads((RUN/'hour_selection/selection.json').read_text());demo=json.loads((DEMO/'forecast_manifest.json').read_text())
 peaks=pd.read_csv(DEMO/'forecast_summary.csv');names=manifest['station_names'];station=names[0]
 fig,axes=plt.subplots(3,1,figsize=(9.5,8))
 for ax,h,H in zip(axes,['next_hour','next_day','next_week'],[4,96,672]):
  with np.load(DEMO/f'curves_h{H}.npz') as z:
   t=pd.to_datetime(z['forecast_timestamps']);j=z['station_names'].tolist().index(station);normal=z['primary'][:,j];alt=z['peak_emphasis'][:,j] if H!=4 else None
  ax.plot(t,normal,color='#16344a',lw=1.6,label='Primary forecast')
  if alt is not None:ax.plot(t,alt,color='#b57a2b',lw=1.2,ls='--',label='Peak-emphasis alternative')
  locator=mdates.AutoDateLocator(minticks=4,maxticks=7);ax.xaxis.set_major_locator(locator);ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
  ax.set_title(h.replace('_',' ').title()+' | '+station.replace('_11kV','/11 kV'),fontsize=10,loc='left');ax.set_ylabel('Predicted MW');ax.grid(alpha=.15);ax.legend(fontsize=8)
 fig.tight_layout(h_pad=2);fig.savefig(RUN/'endpoint_example_curves.png',dpi=175);plt.close(fig)
 styles=getSampleStyleSheet();styles.add(ParagraphStyle(name='BodyFinal',fontName='Helvetica',fontSize=9.1,leading=12.8,spaceAfter=7,textColor=colors.HexColor('#243848')))
 styles.add(ParagraphStyle(name='TableFinal',fontName='Helvetica',fontSize=7.8,leading=10.3));styles.add(ParagraphStyle(name='TitleFinal',fontName='Helvetica-Bold',fontSize=23,leading=27,spaceAfter=15,textColor=colors.HexColor('#16344a')))
 styles['Heading1'].fontSize=14;styles['Heading1'].textColor=colors.HexColor('#007e87');story=[]
 def p(s):story.append(Paragraph(s,styles['BodyFinal']))
 def title(s):story.append(Paragraph(s,styles['TitleFinal']))
 def h(s):story.append(Paragraph(s,styles['Heading1']))
 def table(rows,widths):
  t=Table([[Paragraph(html.escape(str(x)).replace('\n','<br/>'),styles['TableFinal']) for x in row] for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT')
  t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e6eff2')),('LINEBELOW',(0,0),(-1,0),.6,colors.HexColor('#007e87')),('LINEBELOW',(0,1),(-1,-1),.2,colors.HexColor('#d8e2e5')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]))
  story.append(t);story.append(Spacer(1,9))
 title('Final development models and forecast files')
 p('Substation demand forecasting | 31 stations | Training cutoff: 1 May 2024 | FY2025 test pending')
 h('What has been completed')
 p('Candidate roles are fixed and new models have been fitted using information before 1 May 2024. The package contains the fitted models, preprocessing references, code, verification evidence and demonstration forecasts. Earlier model experiments remain unchanged.')
 table([['Forecast','Primary curve','Peak-sensitive alternative','Points per station'],['Next hour','Weekly-seasonal ETS with damped trend','Existing hourly role; one forecast',4],['Next day','Normal-training Extra Trees','High-demand-weighted Extra Trees',96],['Next week','Normal-training Extra Trees','High-demand-weighted Extra Trees',672]],[72,164,194,77])
 p('Both tree roles use 160 trees, depth 18, minimum leaf size 4 and feature fraction .85. The peak alternative gives high-demand training examples relative weight 4, then rescales weights within each station to preserve equal total station weight. Both versions use the same examples.')
 h('What full-period refitting means here')
 p('Station references use the complete available trusted development prefix: 1 May 2019 00:15 to 30 April 2024 23:45. Each tree horizon uses 19,995 balanced point examples drawn from this period, 645 per station. This preserves the tested sample budget; it does not fit every possible historical quarter-hour and lead pair.')
 p('ETS follows the evaluated policy: smoothing parameters per station use its latest clean 2-8 weeks before the cutoff. Its forecast states use available clean history at issue time. The hourly seasonal/trend variant was chosen using an earlier development window.')
 h('Demonstration scope')
 p('All 31 endpoint histories are eligible. Forecasts are issued at 30 April 2024 23:45 and begin at 1 May 2024 00:00. There are five CSVs and 47,740 predicted values: one hourly curve and two day/week variants. Future actual readings are not loaded or scored.')
 p('The fitted models are final development artifacts. Their accuracy still requires the reserved FY2025 evaluation. These May 2024 demonstration curves are not a current live data feed.')
 story.append(PageBreak())
 title('Hourly choice and the data boundary')
 p('The declared ETS selection procedure trains smoothing parameters using observations before 1 February 2024. It compares four variants on 18 scheduled issue times in the February-April development window, then refits the chosen variant before 1 May 2024.')
 rows=[['Seasonal period','Trend','Selection MAE (MW)']]
 for r in selection['selection_records']:rows.append(['Daily (96 steps)' if r['config']['period']==96 else 'Weekly (672 steps)','Damped additive' if r['config']['damped'] else 'Additive',f"{r['mae_mw']:.6f}"])
 table(rows,[185,190,132])
 p(f"Weekly seasonality with damped trend had the smallest selection MAE. The selection cohort contains {selection['eligible_station_curves']} eligible station curves out of {selection['possible_station_curves']} planned ({selection['coverage_percent']:.2f}%), with at least {selection['minimum_station_curves']} curves per station.")
 p('This score chooses a setting on a sampled development window. It is not an independent final-test accuracy result. The earlier five-fold studies remain the development evidence; the new fitted models await the reserved evaluation.')
 h('Strict separation from future actuals')
 table([['Stage','Observation boundary','Purpose'],['Tree references and training targets','Strictly before 1 May 2024','Final development fit'],['Hourly selection','Train before 1 February; choose before 1 May','Choose ETS period/trend'],['Endpoint forecast issue','30 April 2024 23:45','Known past observations only'],['First forecast timestamp','1 May 2024 00:00','Prediction with no target provided'],['Reserved FY2025 evaluation','Not scored in this stage','Independent final check after frozen choices']],[137,190,180])
 p('A forecast requires a measured current reading and one usable week of past inputs. It does not require future demand to exist. Long gaps remain missing, and carry-forward is limited to one hour. Calendar fields beyond the issue time are known in advance; demand inputs all refer to past observations.')
 p('Publisher local dates and the ordered quarter-hour grid are retained. No UTC or daylight-saving conversion is applied. Any later external-data join must respect this time convention.')
 story.append(PageBreak())
 title('The demonstration forecast curves')
 p('The first station in source order, '+station.replace('_11kV','/11 kV')+', illustrates the saved outputs. The station was chosen by source order, not by future error. Only predictions are shown: no actual future readings were supplied.')
 story.append(Image(str(RUN/'endpoint_example_curves.png'),width=507,height=427))
 table([['Horizon','First prediction','Last prediction'],['Hour','1 May 2024 00:00','1 May 2024 00:45'],['Day','1 May 2024 00:00','1 May 2024 23:45'],['Week','1 May 2024 00:00','7 May 2024 23:45']],[70,218,219])
 p('The primary and peak-emphasis curves can cross. Extra weighting changes learned decisions; it does not create a guaranteed upper forecast. The alternative is a point forecast, not a calibrated prediction interval or a capacity limit.')
 story.append(PageBreak())
 title('Predicted peaks at every station')
 p('Maximum predicted MW within each requested curve. These are forecast summaries, not comparisons with measured peaks. Day/week alternatives are labelled P for primary and E for peak emphasis. Exact timestamps and full curves are in the CSV files.')
 rows=[['Substation','Hour P','Day P','Day E','Week P','Week E']]
 for name in names:
  values=[]
  for horizon,role in [('next_hour','primary'),('next_day','primary'),('next_day','peak_emphasis'),('next_week','primary'),('next_week','peak_emphasis')]:
   r=peaks[(peaks['station']==name)&(peaks['horizon']==horizon)&(peaks['role']==role)].iloc[0];values.append(f"{r['forecast_peak_mw']:.2f}")
  rows.append([name.replace('_11kV','/11 kV')]+values)
 table(rows,[205,50,63,63,63,63])
 p('All stations have usable endpoint history. Earlier periods had lower eligibility, so this availability does not establish forecasting service during long recording failures. Real zero/negative observations and predictions are retained; no difficult source peak was clipped.')
 story.append(PageBreak())
 title('Verification, files and the next step')
 c=v['counts']
 table([['Check','Passed count'],['New cutoff, weighting and target-free inference tests',11],['Training rows checked in two index sets',c['training_rows']],['Station weight totals checked',c['station_weight_checks']],['Tree models reloaded',c['tree_model_reload_checks']],['Tree forecast values replayed',c['tree_forecast_points_replayed']],['ETS station-fit records inspected',c['ETS_station_fit_records']],['Endpoint ETS reference forecasts',c['ETS_endpoint_reference_checks']],['CSV forecast files verified',c['forecast_csv_files']],['Total forecast values checked',c['forecast_values_checked']]],[370,137])
 p('References are independently recomputed from trusted pre-cutoff observations. Training curves end before the cutoff. Reloaded tree models reproduce every saved demonstration value, and all station ETS forecasts match the installed reference implementation. These functional checks provide no new accuracy estimate.')
 h('Files ready to use')
 p('runs/final_refit_v1/models contains four Extra Trees files and the hourly ETS parameter file. data_preparation.npz and training_references.npz hold station order, feature names and training-only references. MODEL_CARD.md describes roles, limits and the frozen specification.')
 p('demonstrations/endpoint_forecast contains next_hour_primary.csv, next_day_primary.csv, next_day_peak_emphasis.csv, next_week_primary.csv and next_week_peak_emphasis.csv. forecast_summary.csv contains predicted peaks; station_history_status.csv explains availability; forecast_manifest.json explicitly marks the curves unscored.')
 p('Run forecast_final.py --output-name endpoint_repeat in the project Python environment to reproduce the endpoint curves without refitting. The current adapter supports this endpoint only. It rejects earlier issue times because final parameters must not be used to score historical backcasts.')
 h('Reserved evaluation comes next')
 p('Keep the primary and peak-emphasis roles fixed, rebuild FY2025 with the confirmed station identities, and evaluate using only observations available at each issue time. Models and training scales remain frozen. Do not select new settings using final-test errors.')
 p('The data still cover 31 stations. Repeated profiles and exceptional source peaks remain unconfirmed, and their conservative quality treatment is a sensitivity assumption. Four additional named identities are needed to reach 35. The model bundle includes fitted models, canonical development inputs, quality labels, code and example outputs; the full project retains prior experiments and raw publisher archives.')
 pdf=ROOT/'output/pdf/Final_Development_Models_and_Forecasts.pdf';pdf.parent.mkdir(parents=True,exist_ok=True)
 def footer(canvas,doc):
  canvas.setStrokeColor(colors.HexColor('#cfdee3'));canvas.line(44,38,551,38);canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#55707e'));canvas.drawString(44,25,'Substation forecasting | Final development fit | FY2025 accuracy unscored');canvas.drawRightString(551,25,str(doc.page))
 SimpleDocTemplate(str(pdf),pagesize=A4,leftMargin=44,rightMargin=44,topMargin=43,bottomMargin=50,title='Final Development Models and Forecasts',author='Load Forecasting Project').build(story,onFirstPage=footer,onLaterPages=footer)
 reader=PdfReader(pdf);assert len(reader.pages)==5,f'Expected 5 pages, found {len(reader.pages)}';print(pdf,len(reader.pages),'pages',flush=True)

if __name__=='__main__':main()
