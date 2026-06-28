import os
from flask import Flask, render_template, jsonify, request, send_from_directory
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize DB on start
from database.db import (
    init_db, get_inventory, insert_disaster, insert_prediction, 
    insert_deficits, get_deficits_by_prediction, get_prediction_details, 
    get_latest_prediction, get_prediction_history
)
from models.resource_predictor import get_predictor
from utils.weather import get_weather
from utils.impact_score import calculate_impact_score
from utils.route_planner import plan_route, BASE_NODES

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'aashray-secret-key-18972')

# Initialize SQLite database and seed initial resources
with app.app_context():
    init_db()
    # Eagerly load the model to train if needed and verify on startup
    try:
        get_predictor()
    except Exception as e:
        print(f"Error during model initialization: {str(e)}")

# --- PAGE ROUTERS ---

@app.route('/')
@app.route('/dashboard')
def dashboard():
    pred_id = request.args.get('prediction_id')
    if pred_id:
        try:
            latest_pred = get_prediction_details(int(pred_id))
        except (ValueError, TypeError):
            latest_pred = get_latest_prediction()
    else:
        latest_pred = get_latest_prediction()
        
    inventory = get_inventory()
    bases = list(BASE_NODES.keys())
    return render_template('dashboard.html', latest=latest_pred, inventory=inventory, bases=bases)

@app.route('/predict')
def predict_page():
    return render_template('predict.html')

@app.route('/route-planner')
def route_planner_page():
    return render_template('route_planner.html', bases=BASE_NODES)

@app.route('/history')
def history_page():
    history = get_prediction_history()
    return render_template('history.html', history=history)

@app.route('/translations/<filename>')
def serve_translation(filename):
    """Exposes translation JSON dictionaries to the frontend."""
    translations_dir = os.path.join(app.root_path, 'translations')
    return send_from_directory(translations_dir, filename)

# --- API ENDPOINTS ---

@app.route('/api/weather', methods=['GET'])
def api_weather():
    """Fetches weather data for a given city or coordinates."""
    city = request.args.get('city')
    lat_str = request.args.get('lat')
    lon_str = request.args.get('lon')
    
    if not city and (not lat_str or not lon_str):
        return jsonify({'error': 'Please provide either a city name or latitude and longitude coordinates.'}), 400
        
    try:
        if city:
            weather_data = get_weather(city=city)
        else:
            weather_data = get_weather(lat=float(lat_str), lon=float(lon_str))
        return jsonify(weather_data)
    except Exception as e:
        return jsonify({'error': f'Failed to fetch weather: {str(e)}'}), 500

@app.route('/api/impact-score', methods=['POST'])
def api_impact_score():
    """Calculates the Disaster Impact Score and Risk Level."""
    data = request.get_json() or {}
    
    # Input validation
    disaster_type = data.get('disaster_type')
    affected_population = data.get('affected_population')
    severity_level = data.get('severity_level')
    weather_data = data.get('weather_data')
    
    if not disaster_type or affected_population is None or severity_level is None:
        return jsonify({'error': 'Missing required parameters: disaster_type, affected_population, severity_level'}), 400
        
    try:
        affected_population = int(affected_population)
        severity_level = int(severity_level)
    except ValueError:
        return jsonify({'error': 'affected_population and severity_level must be integers.'}), 400
        
    if affected_population < 0:
        return jsonify({'error': 'Population cannot be negative.'}), 400
    if not (1 <= severity_level <= 5):
        return jsonify({'error': 'Severity level must be an integer between 1 and 5.'}), 400
        
    if not weather_data:
        weather_data = {}
        
    try:
        result = calculate_impact_score(disaster_type, affected_population, severity_level, weather_data)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': f'Calculation error: {str(e)}'}), 500

@app.route('/api/predict', methods=['POST'])
def api_predict():
    """
    Simulates a disaster, runs AI resource forecasting, computes deficits, 
    and saves all records to the SQLite database.
    """
    data = request.get_json() or {}
    
    disaster_type = data.get('disaster_type')
    affected_population = data.get('affected_population')
    severity_level = data.get('severity_level')
    area_type = data.get('area_type')
    latitude = data.get('latitude')
    longitude = data.get('longitude')
    weather_data = data.get('weather_data')
    
    # Inputs validation
    if not all([disaster_type, area_type]) or affected_population is None or severity_level is None or latitude is None or longitude is None:
        return jsonify({'error': 'Missing required fields for prediction'}), 400
        
    try:
        affected_population = int(affected_population)
        severity_level = int(severity_level)
        latitude = float(latitude)
        longitude = float(longitude)
    except ValueError:
        return jsonify({'error': 'Invalid numerical inputs'}), 400
        
    if affected_population <= 0:
        return jsonify({'error': 'Affected population must be greater than 0.'}), 400
    if not (1 <= severity_level <= 5):
        return jsonify({'error': 'Severity level must be between 1 and 5.'}), 400
    if area_type not in ['urban', 'rural']:
        return jsonify({'error': 'Area type must be either "urban" or "rural".'}), 400
    if disaster_type not in ['flood', 'earthquake', 'cyclone', 'landslide', 'drought']:
        return jsonify({'error': 'Disaster type must be one of: flood, earthquake, cyclone, landslide, drought.'}), 400
    if not (-90 <= latitude <= 90) or not (-180 <= longitude <= 180):
        return jsonify({'error': 'Coordinates out of bounds.'}), 400
        
    # If weather was not supplied, auto-fetch it dynamically using coordinate values
    if not weather_data:
        try:
            weather_data = get_weather(lat=latitude, lon=longitude)
        except Exception:
            weather_data = {'temperature': 25.0, 'humidity': 60, 'wind_speed': 10.0, 'rainfall': 0.0}
            
    try:
        # 1. Run ML Resource Prediction
        predictor_model = get_predictor()
        predictions_res = predictor_model.predict(
            disaster_type=disaster_type,
            affected_population=affected_population,
            severity_level=severity_level,
            area_type=area_type,
            temperature=weather_data.get('temperature', 25.0),
            humidity=weather_data.get('humidity', 60),
            wind_speed=weather_data.get('wind_speed', 10.0),
            rainfall=weather_data.get('rainfall', 0.0)
        )
        
        # 2. Calculate Disaster Impact Score
        impact_result = calculate_impact_score(disaster_type, affected_population, severity_level, weather_data)
        
        # 3. Store Disaster in Database
        disaster_id = insert_disaster(
            disaster_type=disaster_type,
            population=affected_population,
            severity=severity_level,
            area_type=area_type,
            lat=latitude,
            lon=longitude
        )
        
        # 4. Store Prediction in Database
        prediction_id = insert_prediction(
            disaster_id=disaster_id,
            food=predictions_res['food_kits'],
            water=predictions_res['water_bottles'],
            medical=predictions_res['medical_kits'],
            teams=predictions_res['rescue_teams'],
            impact_score=impact_result['score'],
            risk_level=impact_result['risk_level']
        )
        
        # 5. Compute Deficits and Store
        inventory = get_inventory()
        deficits_list = []
        for rtype, req_qty in predictions_res.items():
            avail_qty = inventory.get(rtype, 0)
            def_qty = max(0, req_qty - avail_qty)
            deficits_list.append({
                'resource_type': rtype,
                'required_qty': req_qty,
                'available_qty': avail_qty,
                'deficit_qty': def_qty
            })
            
        insert_deficits(prediction_id, deficits_list)
        
        return jsonify({
            'success': True,
            'disaster_id': disaster_id,
            'prediction_id': prediction_id,
            'predictions': predictions_res,
            'impact': impact_result
        })
        
    except Exception as e:
        return jsonify({'error': f'Prediction execution failed: {str(e)}'}), 500

@app.route('/api/deficit/<int:prediction_id>', methods=['GET'])
def api_deficit(prediction_id):
    """Returns required, available, deficit, and shortage flag for a prediction."""
    try:
        deficits, shortage_flag = get_deficits_by_prediction(prediction_id)
        if not deficits:
            return jsonify({'error': f'Deficit details for prediction ID {prediction_id} not found.'}), 404
        return jsonify({
            'prediction_id': prediction_id,
            'deficits': deficits,
            'shortage_flag': shortage_flag
        })
    except Exception as e:
        return jsonify({'error': f'Failed to retrieve deficits: {str(e)}'}), 500

@app.route('/api/route', methods=['POST'])
def api_route():
    """Plans shortest route from origin base to disaster site, adjusting for weather."""
    data = request.get_json() or {}
    
    origin = data.get('origin')
    dest_lat = data.get('destination_lat')
    dest_lon = data.get('destination_lon')
    weather_data = data.get('weather_data')
    severity = data.get('severity', 3)
    
    if not origin or dest_lat is None or dest_lon is None:
        return jsonify({'error': 'Missing routing parameters: origin, destination_lat, destination_lon'}), 400
        
    try:
        dest_lat = float(dest_lat)
        dest_lon = float(dest_lon)
        severity = int(severity)
    except ValueError:
        return jsonify({'error': 'Invalid coordinates or severity level.'}), 400
        
    try:
        route_details = plan_route(
            origin_name=origin,
            dest_lat=dest_lat,
            dest_lon=dest_lon,
            weather_data=weather_data,
            severity=severity
        )
        if not route_details:
            return jsonify({'error': 'Route could not be calculated.'}), 404
        return jsonify(route_details)
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 400
    except Exception as e:
        return jsonify({'error': f'Routing calculation failed: {str(e)}'}), 500

if __name__ == '__main__':
    # Make sure models/model.pkl exists on startup by accessing predictor
    get_predictor()
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port)
