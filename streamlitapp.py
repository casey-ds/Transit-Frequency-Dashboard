import streamlit as st, pandas as pd, streamlit_folium as st_folium


st.title('Seattle Transit Frequency Map Viewer')

with open('data/maps/6-20-weekday-0-10-map.html', 'r') as f:
    html_data = f.read()

st.iframe(html_data, height=1200)

