'''
===============================
Custom Function: get_nine_box
===============================

This function:
- Accepts a role_id (R1, R2, R3 ... or the role title)
- Calls the Succession Navigator mock PMS API (/ninebox)
- Returns the 9-box grid (performance x potential) as readable text and as JSON
'''
# ===============================
# Import Required Python Libraries
# ===============================

import json
import urllib.error
import urllib.request

BASE_URL = 'https://succession-navigator-pms.onrender.com'
API_KEY = 'PASTE-YOUR-SN_API_KEY-HERE'

# ===============================
# Main Function Entry Point
# ===============================

def main(inputs, context):
    '''Input parameter:  role_id (Text)
    Output schema:     role_id, role_title, grid_text, result (Text)
    '''

    # ===================================================
    # 1. INPUTS
    # ===================================================
    role_id = str(getattr(inputs, 'role_id', '') or '').strip()
    if not role_id:
        raise Exception('Please provide role_id, for example R1, R2 or R3')
    context.log(f'Fetching 9-box grid for {role_id}')

    # ===================================================
    # 2. CALL THE API
    # ===================================================
    request = urllib.request.Request(
        BASE_URL + '/ninebox',
        method='POST',
        data=json.dumps({'role_id': role_id}).encode(),
        headers={'Content-Type': 'application/json', 'X-API-Key': API_KEY},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors='replace')
        context.log(f'API error {error.code}: {detail}')
        raise Exception(f'API returned {error.code}: {detail}')

    # ===================================================
    # 3. BUSINESS LOGIC: one line per box, from box 9 down to box 1
    # ===================================================
    grid = data.get('grid', {})
    boxes = sorted(grid.items(), key=lambda item: -int(item[0].split()[0]))
    lines = [f"{label}: {', '.join(names) if names else 'nobody'}" for label, names in boxes]
    grid_text = '\n'.join(lines)
    context.log(f"9-box for {data.get('role_id')}: {len(data.get('people', []))} people placed")

    # ===================================================
    # 4. OUTPUT: one key per output field
    # ===================================================
    return {
        'role_id': data.get('role_id', ''),
        'role_title': data.get('role_title', ''),
        'grid_text': grid_text,
        'result': json.dumps(data),
    }
