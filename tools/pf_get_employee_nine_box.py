'''
===============================
Custom Function: get_employee_nine_box
===============================

This function:
- Accepts an employee ID (e.g. E005) or a name (e.g. Priya)
- Calls the Succession Navigator mock PMS API (/employee/ninebox)
- Returns the employee's details with their 9-box rating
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
    '''Input parameters:  emp_id (Text), name (Text). Fill either one.
    Output schema:      emp_id, name, current_role, level, department, nine_box_label,
                        performance, potential, summary_text, result (Text)
                        nine_box (Number), years_at_company (Number), high_risk (Boolean)
    '''

    # ===================================================
    # 1. INPUTS
    # ===================================================
    emp_id = str(getattr(inputs, 'emp_id', '') or '').strip()
    name = str(getattr(inputs, 'name', '') or '').strip()
    if not emp_id and not name:
        raise Exception('Please provide emp_id (e.g. E005) or name (e.g. Priya)')
    context.log(f'Fetching employee {emp_id or name}')

    # ===================================================
    # 2. CALL THE API
    # ===================================================
    body = {'emp_id': emp_id} if emp_id else {'name': name}
    request = urllib.request.Request(
        BASE_URL + '/employee/ninebox',
        method='POST',
        data=json.dumps(body).encode(),
        headers={'Content-Type': 'application/json', 'X-API-Key': API_KEY},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors='replace')
        context.log(f'API error {error.code}: {detail}')
        raise Exception(f'API returned {error.code}: {detail}')

    box = data.get('nine_box', {})
    context.log(f"{data.get('name')}: box {box.get('box')} {box.get('label')}")

    # ===================================================
    # 3. OUTPUT: one key per output field
    # ===================================================
    return {
        'emp_id': data.get('emp_id', ''),
        'name': data.get('name', ''),
        'current_role': data.get('current_role', ''),
        'level': data.get('level', ''),
        'department': data.get('department', ''),
        'years_at_company': data.get('years_at_company', 0),
        'nine_box': box.get('box', 0),
        'nine_box_label': box.get('label', ''),
        'performance': box.get('performance', ''),
        'potential': box.get('potential', ''),
        'high_risk': bool(data.get('high_risk', False)),
        'summary_text': data.get('summary_text', ''),
        'result': json.dumps(data),
    }
