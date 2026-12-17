import pandas as pd
import plotly.express as px
import streamlit as st
st.set_page_config(page_title="COVID-19 Country Dashboard", layout="wide")
#Configure the browser tab title and wide page layout 
st.title("COVID-19 Country Dashboard")
st.write("Compare historical reported COVID-19 cases across coutries and regions.")
st.caption("Johns Hopkins CSSE archive | January 22, 2020 - March 9, 2023 | Not live data")
#show the user the data coverage and clarify that the archive is not live 

#Step 1 Download and clean data once 
#lets streamlit reuse the function result for 3600 seconds
@st.cache_data(ttl=3600)
#define the function that returns the cleaed dataset
def load_covid_data():
    url = (
        "https://raw.githubusercontent.com/CSSEGISandData/COVID-19/"
        "refs/heads/master/csse_covid_19_data/"
        "csse_covid_19_time_series/"
        "time_series_covid19_confirmed_global.csv"
    )
    covid_df=pd.read_csv(url)
    date_columns=covid_df.columns[4:] 
    #this line stores the dates only, the first 4 columns are geographic metadata
    covid_df[date_columns]=covid_df[date_columns].apply(pd.to_numeric, errors="raise")
    #turn the date into a numeric format and refuses nonnumeric case values instead of slightly changing them
    if covid_df[date_columns].isna().any().any():
        raise ValueError("Missing case counts in the source dataset")
    #.isna() identify missing entries, the first .any() checks each column, 
    # the second .any() checks whether any date columns has a missing entry 
    #raise an error instead of proceeding with incomplete totals
    #sum all geographic rows with the same source country_region label
    country_df=covid_df.groupby("Country/Region")[date_columns].sum()
    #groups rows by country/region;select only date columns;sum the values within each group
    #The resulting country names are the index and dates are the columns
    cumulative=country_df.T
    #.T transposes the dataset now dates are rows, countries are columns
    cumulative.index=pd.to_datetime(cumulative.index, format="%m/%d/%y")
    #pd.to_datetime converts date strings to date time objects using month/day/2-digit year
    cumulative=cumulative.sort_index()
    #order the datetime rows from earliest to latest
    cumulative.index.name="Date"
    #Name the datatime index "Date" so it has a meaningful name when converted to a column 
    return cumulative 

#start a try block so that failure to retrieve data can be handled gracefully 
try:
    cumulative=load_covid_data()
except Exception as error:
    st.error(f"Could not load the JHU case dataset: {error}")
    st.stop()
# st.stop stops the current script execution 

#Calculate daily changes before restricting the date range
#The first observation has no previous day and is therefore missing (NaN)
daily=cumulative.diff()
#subtracts the row before each row, seperately for each country, the default axis is 0,the first row is NaN
countries=st.sidebar.multiselect(
    "Countries/regions",
    options=list(cumulative.columns), 
    default=["US","Japan","Taiwan*"],
)
#create a sidebar that allows the user to choose thier preferred countries with a default of 3 countries
case_type=st.sidebar.radio("Case display", ("Daily cases","Cumulative cases"))
#let the user choose the display option and return which one does the user choose
date_range=st.sidebar.date_input(
    "Date range",
    value=(cumulative.index.min().date(), cumulative.index.max().date()),
    min_value=cumulative.index.min().date(),
    max_value=cumulative.index.max().date(),
)
#set the default of the date choice sidebar to the first and last date
#.date() returns a sate without time
show_average=False
#set the average option to False initially 
if case_type=="Daily cases":
    show_average=st.sidebar.checkbox("Show 7-day moving average")
# only in daily mode display a checkbox and save its True/False value

#Stop cleanly when a selection is incomplete
if len(countries)==0:
    st.info("Select at least one country or region from the sidebar.")
    st.stop()
if len(date_range)!=2:
    st.info("Select both a start and end date.")
    st.stop()
# if the user choose zero country or didn't choose a complete start date and end date range 
# stop the current script execution, which is stop the current rerun and give 
start=pd.Timestamp(date_range[0])
end=pd.Timestamp(date_range[1])
#convert the beginning of the selected interval into a Pandas timestamp
#convert the end to the same type, matching the dataframe's index

#Select the displayed measure; smooth before filtering to preserve earlier dates 
if case_type=="Cumulative cases":
    cases=cumulative
    y_label="Cumulative confirmed cases"
elif show_average:
    cases=daily.rolling(7, min_periods=7).mean()
    y_label="Daily cases (7-day average)"
    #if the show 7-day checkbox is checked, create a windows that moves down the rows as a unit of 7 rows
    #min_periods=7 keep that window to have at least 7 accessible values everytime, means no NaN 
    #.mean() takes the average of the current windows
else:
    cases=daily
    y_label="Daily net change in confirmed cases"

#subset both the date rows and country columns, then reshape for plotly 
visible=cases.loc[start:end, countries]
#select date rows inclusively and the selected country columns
plot_df=visible.reset_index().melt(
    id_vars="Date", var_name="Country/Region", value_name="Cases"
)
#makes date a normal column. .melt() starts converting wide tables to long tables
#with a row for every country/date pair 
#keep date as the identifier; name the formerly seperate country columns Country/Region
#name their numeric values Cases
fig=px.line(
    plot_df, x="Date", y="Cases", color="Country/Region",
    labels={"Cases": y_label}, #replace the generic Cases label with the measure-specific label
    title=y_label+"by country / region",
    hover_data={"Date": "|%b %d, %Y","Cases": ":,.1f"}
)
fig.update_layout(hovermode="x unified", legend_title_text="Country / region")
#sets a common hover readout for each date and a meaningful legend title 
st.plotly_chart(fig)
#render the plotly graph within streamlit 

#Summary values use the original counts rather than smoothed counts
summary=pd.DataFrame({
    "Cumulative cases on end date": cumulative.loc[end,countries],
    "Net change in selected dates": daily.loc[end, countries].sum(min_count=1)-cumulative.loc[start, countries],
    "Days with a known daily change": daily.loc[start:end, countries].count(),
})
st.subheader("Selected period summary")
#display the summary heading 
st.dataframe(summary)
st.caption("Net change sums the known daily changes in the selected interval")

#Explain limitations so the user interprets the graph appropriately
st.subheader("Data and Interpretation")
st.write(
    "Daily values are differences between consecutive cumulative reports, not "
    "neccessarily infections that occured on that date. Negative changes are "
    "retained as reporting corrections. The first daily change and first "
    "six subsequent days of the 7-day average are unavailable. "
    "Raw counts are not adjusted for population; reporting and testing differ."
)
st.markdown(
    "[JHU CSSE global confirmed cases source]"
    "(https://raw.githubusercontent.com/CSSEGISandData/COVID-19/"
    "refs/heads/master/csse_covid_19_data/"
    "csse_covid_19_time_series/"
    "time_series_covid19_confirmed_global.csv)"
)