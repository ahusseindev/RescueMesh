# UI Demo Script (2 minutes)

1. (0:00) Run `streamlit run ui/app.py`. Show the 5 tabs and the KPI bar.
2. (0:20) Map tab with fake data: road colors = congestion, dashed grey = closed road, crosses = hospitals, stars = incidents (size = severity), triangles = ambulances (color = status).
3. (0:50) Uncheck "Use fake data" to show the real model. Press Step, then Run 10 steps.
4. (1:10) Move the Replay slider back in time and show the yellow "Replay mode" warning.
5. (1:30) Select scenario S3_road_closures, press Reset, Run N, and show the routes drawn on the map.
6. (1:50) Close a road from Events and show the ambulance replanning (once model.inject_event exists).