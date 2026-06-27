# Aashray — AI-Powered Disaster Management Support Platform

Aashray is a full-stack disaster management decision-support application built for emergency response teams, disaster authorities, and NGOs in India. It assists in assessing disaster severity, predicting resource demands using machine learning, analyzing supply deficits, and routing logistics fleets.

## Features
1. **AI-Based Resource Prediction**: Uses a RandomForestRegressor to predict requirements for food kits, water bottles, medical kits, and rescue teams.
2. **Deficit Forecasting**: Checks predictions against active database inventory to warn about active shortages.
3. **Disaster Impact Score**: Calculates a composite 0-100 severity index including real-time weather alerts.
4. **Real-time Weather Integration**: Pulls live temperature, humidity, wind speed, and rain conditions from OpenWeatherMap (with robust simulation fallbacks).
5. **Emergency Route Planner**: Computes Dijkstra shortest path over Indian cities and adjusts vehicle dispatch speeds based on weather extremes.
6. **Multi-language Support**: Seamless client-side toggles for English, Hindi, Tamil, Telugu, and Bengali.

---

## Getting Started

### 1. Prerequisite & Virtual Environment Setup
Ensure you have Python 3.9+ installed. Run the following to configure the isolated environment:

```bash
# Clone or navigate to the directory
cd aashray

# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Environment Configurations
Create a `.env` file based on `.env.example` and place your OpenWeatherMap API key (if you don't have one, a simulation fallback will automatically generate realistic conditions):

```env
FLASK_APP=app.py
FLASK_ENV=development
OPENWEATHER_API_KEY=YOUR_OPENWEATHER_API_KEY_HERE
```

### 4. Train the ML Model
Before running the server, train the RandomForestRegressor model on synthetic disaster rows:

```bash
python models/train_model.py
```
This generates `models/model.pkl` in the workspace.

### 5. Launch the Server
```bash
python app.py
```
Visit the local dashboard at: [http://127.0.0.1:5000](http://127.0.0.1:5000)
