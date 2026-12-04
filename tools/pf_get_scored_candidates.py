'''
===============================
Custom Function: get_scored_candidates
===============================

This function:
- Accepts a role_id (R1, R2, R3 ... or the role title)
- Calls the Succession Navigator mock PMS API
- Returns the ranked shortlist and the fields the workflow needs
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
    Output schema:     role_id, role_title, shortlist_text, development_queue, result (Text)
                       needs_development (Boolean)
    '''

    # ===================================================
    # 1. INPUTS
    # ===================================================
    role_id = str(getattr(inputs, 'role_id', '') or '').strip()
    if not role_id:
        raise Exception('Please provide role_id, for example R1, R2 or R3')
    context.log(f'Fetching scored candidates for {role_id}')

    # ===================================================
    # 2. CALL THE API
    # ===================================================
    request = urllib.request.Request(
        BASE_URL + '/candidates/scored',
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

    context.log(f"API returned role {data.get('role_id')} with {len(data.get('shortlist', []))} shortlisted")

    # ===================================================
    # 3. OUTPUT: one key per output field
    # ===================================================
    return {
        'role_id': data.get('role_id', ''),
        'role_title': data.get('role_title', ''),
        'shortlist_text': data.get('shortlist_text', ''),
        'needs_development': bool(data.get('needs_development', False)),
        'development_queue': data.get('development_queue') or '',
        'result': json.dumps(data),
    }
