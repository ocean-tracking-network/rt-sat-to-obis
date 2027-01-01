from IPython.display import display, HTML
import binascii
import hashlib
import json
import os
import sys
import zipfile
import subprocess

import typing
from collections import defaultdict
from datetime import datetime, date
from functools import partial
from itertools import product
import requests
import hashlib
import hmac
import pandas as pd
import xml.etree.ElementTree as ET
from pathlib import Path
import zipfile
import shutil
from datetime import datetime
from typing import List, Tuple, Any
import subprocess
import pandas as pd
import os
import tempfile
from typing import Dict, Optional, List, Union, Any, Tuple

import numpy as np
import pandas as pd
import plotly
import requests
from IPython import get_ipython
from ipywidgets import Layout, Checkbox, VBox, Label, Box, Button, widgets, HTML, RadioButtons, Dropdown, Text
from IPython.display import display
from shapely import wkb
import xmltodict
from pandas import json_normalize

from sqlalchemy.engine import Engine
from sqlalchemy import text
import itables
import re
import hmac
import hashlib
import requests
import pandas as pd
from xml.etree import ElementTree as ET
import warnings

from py_nrt.common import run_from_ipython, show_df, show_program_dropdown, show_collectioncode_textbox, evaluate_input, get_notebook_base_url, check_file_exists
from py_nrt.load_nrt_results import get_files_by_pattern
from ipywidgets.widgets import widget, VBox, Text, HTML, RadioButtons

itables.init_notebook_mode()
# WC API endpoint
WC_API_ENDPOINT = 'https://my.wildlifecomputers.com/services/'

import os
import requests
import zipfile
from pathlib import Path
from typing import List, Optional
from tqdm import tqdm
import shutil
import time


OTN_SATELLITE_TAGS_TABLE = 'obis.otn_satellite_tags_animals'
TAG_REF_CATALOGNUMBER_MATCH_TABLE = 'obis.vendor_ref_otn_catalognumber_match'

def show_data_upload_mode_radio() -> RadioButtons:
    from IPython.display import display
    date_upload_mode_dict = {
        'nrt': 'Ongoing: near real-time mode',
    }
    choices = list(date_upload_mode_dict.values())

    radio = RadioButtons(options=choices, value=choices[0])
    display(HTML('<h3 style="margin: 0; color: blue;">Please choose project status:</h3>'))
    display(radio)
    return radio

def show_collab_email_textbox() -> Text:
    collab_email_textbox = Text(
        value='',
        placeholder='Collaborator email',
        disabled=False,
        layout=Layout(width='400px')
    )
    display(HTML('<h3 style="margin: 0; color: blue;">Collaborator email on WC portal:</h3>'))
    display(collab_email_textbox)
    return collab_email_textbox


def show_wc_akey_skey_textboxes() -> Tuple[Text, Text]:
    display(HTML('<h3 style="margin: 0; color: blue;">Wildlife Computer portal login: access key and secret key:</h3>'))
    akey_textbox = Text(
        value='',
        placeholder='WC access key',
        disabled=False,
        layout=Layout(width='400px')
    )
    skey_textbox = Text(
        value='',
        placeholder='WC secret key',
        disabled=False,
        layout=Layout(width='400px')
    )
    display(akey_textbox)
    display(skey_textbox)
    return akey_textbox, skey_textbox


def show_controls_for_upload_mode(radio: RadioButtons):
    if not radio.value:
        display(HTML('<h4 style="margin: 0; color: red;">Please select an option to continue...</h4>'))


def get_user_input(user_input_dict: Dict) -> Optional[Tuple]:
    """
    Parse user input
    """
    # Validate all widgets
    for key, widget in user_input_dict.items():
        if not evaluate_input(key, widget):
            return None, None, None, None, None, None, None

    upload_mode = 'delay' if 'delay' in user_input_dict['upload_mode'].value else 'nrt'
    project_id = '_'.join([
        user_input_dict['program'].value,
        user_input_dict['collab_email'].value.replace('@', '_'),
    ])

    return (
        user_input_dict['program'].value,
        upload_mode,
        user_input_dict['collab_email'].value,
        user_input_dict['akey'].value,
        user_input_dict['skey'].value,
        user_input_dict['collectioncode'].value,
        project_id
    )

def wc_get_collab_ids_by_email(a_key: str = None, s_key: str = None, email: str = None, verbose: bool = False) -> str:
    """
    Get collaborator IDs from Wildlife Computers API.
    :param a_key:  Wildlife Computers API Access Key
    :param s_key:  Wildlife Computers API Secret Key
    :param email:  Email address to match a collaborator directly
    :param verbose:  print verbose output
    :return: if only one ID for the collaborator email else display all collaborators in a radio boxes for uers to select
    """

    # Input validation
    if a_key is None:
        raise ValueError("A valid wc.akey (Access Key) must be provided when downloading data from Wildlife Computers")
    if s_key is None:
        raise ValueError("A valid wc.skey (Secret Key) must be provided when downloading data from Wildlife Computers")
    url = WC_API_ENDPOINT

    # Generate hash (SHA256 of "action=get_collaborators" with secret key)
    message = "action=get_collaborators"
    hash_result = hmac.new(s_key.encode('utf-8'), message.encode('utf-8'), hashlib.sha256).hexdigest()

    if verbose:
        print(f"Generated hash: {hash_result}")

    # Prepare headers
    headers = {'X-Access': a_key, 'X-Hash': hash_result}

    # Prepare form data
    data = {'action': 'get_collaborators'}

    try:
        # Make the POST request
        response = requests.post(url, headers=headers, data=data)
        response.raise_for_status()  # Raise exception for bad status codes

        if verbose:
            print(f"Response status: {response.status_code}")
            print(f"Response content (first 500 chars): {response.text[:500]}")

        # Parse XML response
        root = ET.fromstring(response.content)

        # Extract collaborator data
        collaborators = []
        for collaborator in root.findall('.//collaborator'):
            collaborator_dict = {}
            for child in collaborator:
                collaborator_dict[child.tag] = child.text
            collaborators.append(collaborator_dict)

        # Convert to DataFrame
        if collaborators:
            collab_df = pd.DataFrame(collaborators)
        else:
            collab_df = pd.DataFrame()
            if verbose:
                warnings.warn("No collaborators found in response")

        # Try to match the requested email first
        if email is not None and not collab_df.empty and 'email_address' in collab_df.columns:
            match = collab_df[collab_df['email_address'].str.lower() == email.lower()]
            if len(match) == 1:
                collab_id = str(match.iloc[0]['id'])
                if verbose:
                    print(f"Found single collaborator matching email: {email} -> id={collab_id}")
                return collab_id
            elif verbose:
                warnings.warn(f"No single collaborator found matching email: {email}")

        # Fallback: let the user pick from the list
        collab_list = [f"{email_val} - {id_val}" for id_val, email_val in zip(collab_df['id'], collab_df['email_address'])]

        show_df(collab_df, 'collab_df', True)
        print(f'Did not find collaborator by email: {email}. Belows are all collaborator(s) shared project with the login account '
              f'\nCopy the correct email to Collaborator email on WC portal. Or require PI to share the project with login account.')

    except requests.exceptions.RequestException as e:
        raise Exception(f"API request failed: {e}")
    except ET.ParseError as e:
        raise Exception(f"Failed to parse XML response: {e}")
    except Exception as e:
        raise Exception(f"Unexpected error: {e}")

def sha256_hmac(message: str, key: str) -> str:
    """Return HMAC-SHA256 hex digest (WC API uses this)."""
    return hmac.new(
        key.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()



def parse_xml_to_dict(response: str, element: str, verbose=False) -> dict[str,str]:
    """
    Parse specified element and sub-elements from XML response into dict.
    """
    data_dict = xmltodict.parse(response.content)
    flattened_dicts = []
    for element in data_dict.get('data', {}).get(element, {}):
        flattened_dict = flatten_dict(element)
        flattened_dicts.append(flattened_dict)
        if verbose:
            print(f'element_data: {element}')
            print(f'flattened_dict: {flattened_dict}')
    return flattened_dicts

def flatten_dict(nested_dict: dict, parent_key='', separator='_')-> dict:
    """
    Recursively flatten a nested dictionary.

    Args:
        nested_dict: The dictionary to flatten
        parent_key: Used internally for recursion to track parent keys
        separator: The separator to use between nested keys

    Returns:
        A flattened dictionary with keys like 'parent_child_grandchild'
    """
    flattened = {}

    for key, value in nested_dict.items():
        # Create the new key
        new_key = f"{parent_key}{separator}{key}" if parent_key else key

        if isinstance(value, dict):
            # Recursively flatten nested dictionary
            flattened.update(flatten_dict(value, new_key, separator))
        else:
            # Add the key-value pair
            flattened[new_key] = value

    return flattened


def build_request_header(a_key: str, s_key: str, payload: str):
    """
    Build the header of API request
    """
    return {"X-Access": a_key, "X-Hash": sha256_hmac(payload, s_key)}


def get_deployments_for_owner_id(a_key: str, s_key: str, collaborator: str = None, verbose=False) -> pd.DataFrame:
    if not collaborator:
        print('Select a collaborator_id to proceed')
        return pd.DataFrame
    payload = f"action=get_deployments&owner_id={collaborator.split(' - ')[-1]}"
    response = requests.post(WC_API_ENDPOINT, data=payload, headers=build_request_header(a_key, s_key, payload))
    if verbose:
        print(response)
        print(response.text)
    # Parse deployment nodes
    flattened_dicts = parse_xml_to_dict(response, 'deployment')
    deployment_df = pd.DataFrame(flattened_dicts)
    rename_dict = {
        'id': 'tag_uuid',
        'argos_ptt_decimal': 'ptt',
        'argos_program_number': 'tag_program_number',
        'last_location_location_date': 'last_loc_date',
        'labels_category_name': 'label_name',
        'labels_category_label': 'label',
        'last_location_latitude': 'last_loc_lat',
        'last_location_longitude': 'last_loc_lon',
        'tag_tag_type': 'tag_type',
        'source_source': 'tag_type',
        'tag_serial_number': 'serial_number'
    }
    columns = [
        'tag_uuid', 'ptt', 'tag_program_number', 'status', 'tag_type', 'serial_number', 'last_update_date', 'label_name', 'label',
        'last_loc_date','last_loc_lat', 'last_loc_lon',
        'deploy_id','deployment_start_date', 'deployment_end_date',
        'deployment_start_latitude', 'argos_first_uplink_date', 'argos_last_uplink_date'
    ]
    deployment_df = deployment_df.rename(columns=rename_dict)
    # Convert epoch to datetime
    for col in [col for col in deployment_df.columns if col.endswith('_date')]:
        # Ensure numeric conversion first, then parse as Unix timestamp (seconds)
        numeric_values = pd.to_numeric(deployment_df[col], errors='coerce')
        deployment_df[col] = pd.to_datetime(numeric_values, unit='s', utc=True)
    print(f'Showing {len(deployment_df)} tag(s) for collaborator: {collaborator}')
    show_df(deployment_df[columns], 'deployment_df', True)

    return deployment_df


def show_smru_login_or_local_mdb(qc_input_path: str, program: str, upload_mode: str, cid: str, collectioncode, base_url) -> Optional[Tuple]:
    """
    Show WC login text boxes or local .mdb file.

    Args:
        qc_input_path (str): Path to the QC input file/directory
        program (str): The program name for the QC configuration
        upload_mode (str): The upload mode being used
        cid (str): Collection/collaboration identifier
        collectioncode: OTN collection code identifier (type unspecified)
        base_url (str): Base URL for the WC service

    Returns: Tuple of Text for WC user and password
    """
    if upload_mode == 'nrt':
        display(HTML('<h3 style="margin: 0; color: blue;">Near real-time mode require WC login credentials:</h3>'))
        return show_user_passwd_textboxes()
    elif upload_mode == 'delay':
        current_dir = os.path.dirname(__file__)
        relative_path = os.path.join(qc_input_path, program, f'{program}_{cid}', 'mdb')
        folder_path = os.path.join(os.path.dirname(current_dir), relative_path)
        upload_url = os.path.join(base_url, qc_input_path, program, f'{program}_{cid}', 'mdb')

        html_messages = {
            'found': [
                HTML(f'<h3 style="margin: 0; color: blue;">Found {cid}.mdb file in folder: {relative_path}</h3>'),
                HTML(f'<a href="{upload_url}" target="_blank">Click here to view existing {cid}.mdb in new tab.</a>')
            ],
            'missing': [
                HTML(f'<h3 style="margin: 0; color: blue;">Delay mode requires user to upload {cid}.mdb file to below folder: {relative_path}</h3>'),
                HTML(f'<a href="{upload_url}" target="_blank">Click here to upload {cid}.mdb in new tab.</a>')
            ]
        }
        check_file_exists(relative_path, f'{cid}.mdb', html_messages, upload_url, True, False)

        return None, None


def create_folder_instruct_upload_mdb(program, upload_mode, cid, collectioncode) -> Optional[Tuple]:
    pass


def get_path_from_strings(path_string_parts: []) ->Path:
    """
    Construct a Path object from a list of string parts.

    Args:
        path_string_parts (List[str]): List of path components to join

    Returns:
        Path: Combined Path object
    """
    if not path_string_parts:
        return Path()
    parent_path = Path(os.path.sep.join(path_string_parts[0:-1]))
    if not os.path.exists(parent_path):
        parent_path.mkdir(parents=True, exist_ok=True)

    path = Path(path_string_parts[0])
    for part in path_string_parts[1:]:
        path = path / part
    return path


def smru_get_mdb(program: str, cid: str,  user: str, pwd: str, qc_input_path: str, otn_collection_code: str='', timeout: int = 120, verbose: bool = False) -> None:
    """
    Download and extract WC database files.

        program (str): Program name identifier for the database request
        cid (str): Collection IDs to download
        user (str): Username for authentication
        pwd (str): Password for authentication
        qc_input_path (str): Destination directory path for downloaded files
        otn_collection_code (str, optional): OTN collection code identifier. Defaults to ''.
        timeout (int, optional): Timeout in seconds for download operations. Defaults to 120.
        verbose (bool, optional): Whether to show progress bars during download. Defaults to False.
    """

    if qc_input_path is None:
        raise ValueError("dest must be specified")
    if not os.path.exists(qc_input_path):
        Path(qc_input_path).mkdir(parents=True, exist_ok=True)

    download_path = get_path_from_strings([qc_input_path, program, f"{program}_{cid}", 'mdb'])
    download_path.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {cid}.mdb to '{download_path}'")

    if user is None:
        raise ValueError("user must be specified")
    if pwd is None:
        raise ValueError("pwd must be specified")

    print(f'Optional arguments: otn_collection_code: {otn_collection_code}; timeout: {timeout}')

    # Download the CID
    for cid in tqdm([cid], desc=f"Downloading .mdb for {cid}", disable=not verbose):
        # Construct request URL for mdb.zip
        url = f"http://{user}:{pwd}@{WC_API_ENDPOINT}/protected/{cid}/db/{cid}.zip"
        download_and_extract(url, cid, download_path)


def download_and_extract(mdb_url: str, cid: str, dest_path: Path, timeout: int=180, verbose: bool=False) -> None:
    """Download and extract a single CID file."""
    # Destination paths
    zip_path = dest_path / f"{cid}.zip"
    extract_path = dest_path
    try:

        response = requests.get(
            mdb_url,
            timeout=timeout,
            stream=True
        )

        if verbose:
            print(f"response: {response}")

        response.raise_for_status()

        # Save zip file
        with open(zip_path, 'wb') as f:
            if verbose:
                # Show progress bar for download
                total_size = int(response.headers.get('content-length', 0))
                with tqdm(total=total_size, unit='B', unit_scale=True,
                          desc=f"Downloading {cid}", disable=not verbose) as pbar:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                        pbar.update(len(chunk))
            else:
                f.write(response.content)

        # Extract zip file
        if verbose:
            print(f"Extracting {cid}...")

        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(extract_path)

    except requests.exceptions.RequestException as e:
        print(f"Error downloading {cid}: {e}")
        # Clean up partial download if it exists
        if zip_path.exists():
            os.remove(zip_path)
        raise
    except zipfile.BadZipFile as e:
        print(f"Error extracting {cid}: Invalid zip file")
        if zip_path.exists():
            os.remove(zip_path)
        raise
    except Exception as e:
        print(f"Unexpected error processing {cid}: {e}")
        if zip_path.exists():
            os.remove(zip_path)
        raise


def get_all_otn_sat_tags(engine: Engine) -> pd.DataFrame:

    """Fetch all records from the obis.otn_satellite_tags table."""
    sat_tag_df = pd.read_sql_query(
        f'SELECT * FROM {OTN_SATELLITE_TAGS_TABLE}',
        engine
    )
    return sat_tag_df


def prompt_potential_match_otn_tags(engine: Engine, deployment_df: pd.DataFrame, collectioncode: str='unknown', exclude_non_sn=True):
    all_otn_sat_tag_df = get_all_otn_sat_tags(engine)
    print(all_otn_sat_tag_df)
    if exclude_non_sn:
        deployment_df = deployment_df[~deployment_df.serial_number.isna()]

    if collectioncode and collectioncode.lower() !='unknown':
        subset_otn_sat_tag_df = all_otn_sat_tag_df[all_otn_sat_tag_df['tag_collectioncode'] == collectioncode.upper()]
        if not subset_otn_sat_tag_df.empty:
            display(HTML(f'<h3> Found below satellite tag(s) in OTN for specified collectioncode: {collectioncode} </h3>'))
    else:
        subset_otn_sat_tag_df = all_otn_sat_tag_df.copy()

    if subset_otn_sat_tag_df.empty:
        display(HTML(f'<h3> No satellite tags found in OTN for specified collectioncode: {collectioncode}. Displaying all satellite tags in OTN.</h3>'))
        subset_otn_sat_tag_df = all_otn_sat_tag_df.copy()

    show_df(subset_otn_sat_tag_df, save_as_file='otn_sat_tag_df.csv', show_all_rows=True )

    match_df_disp_cols = ['tag_catalognumber', 'tag_locality', 'ptt_code', 'collectornumber', 'tag_startdatetime', 'tag_enddatetime', 'institutioncode', 'collector', 'scientificname', 'commonname', 'organism_id']
    for index, row in deployment_df.iterrows():
        display(HTML(f'<h3>- WC UUID: {row["tag_uuid"]}; ptt: {row.ptt}; serial_number number: {row.serial_number} ({str(row["argos_first_uplink_date"]).split(" ")[0]} to {str(row["argos_last_uplink_date"]).split(" ")[0]})</h3>'))

        # If existing match found, display remove match button.
        existing_match_dict = get_existing_tag_mapping(engine, row['tag_uuid'])
        if existing_match_dict:
            display(HTML(f'<h4>Previously matched to collectornumber: {existing_match_dict["catalognumber"]} on {existing_match_dict["last_updated"].strftime("%Y-%m-%d")} by {"auto-match" if existing_match_dict["auto_match"] else "manual-match"}.</h4>'))
            show_df(subset_otn_sat_tag_df[subset_otn_sat_tag_df["tag_catalognumber"]==existing_match_dict["catalognumber"]], save_as_file='otn_sat_tag_df.csv', show_all_rows=True)
            remove_btn = widgets.Button(description='Remove Match', button_style='primary')
            remove_btn.on_click(partial(do_remove_match, engine, existing_match_dict["catalognumber"], row["tag_uuid"]))
            print('To change this matching, first remove existing matching then run this cell gain.')
            display(remove_btn)
            continue

        # Match to otn_satellite_tags by ptt and serial_number
        match_by_ptt_sn_df = subset_otn_sat_tag_df.loc[
            (subset_otn_sat_tag_df['ptt_code'].astype(str) == str(row['ptt'])) &
            (subset_otn_sat_tag_df['collectornumber'].astype(str) == str(row['serial_number']))
            ]
        if not match_by_ptt_sn_df.empty:
            display(HTML(f'<h4>Found possible matching tag(s) and related animal(s) by ptt and serial_number:</h4>'))
            show_match_widgets(engine, match_by_ptt_sn_df, row["tag_uuid"], match_df_disp_cols)
            continue

        # Match to otn_satellite_tags by PTT
        match_by_ptt_df = subset_otn_sat_tag_df.loc[subset_otn_sat_tag_df['ptt_code'].astype(str) == str(row['ptt'])]
        if not match_by_ptt_df.empty:
            display(HTML(f'<h4>Found possible matching tag(s) and related animal(s) by PTT only:</h4>'))
            show_match_widgets(engine, match_by_ptt_df, row["tag_uuid"], match_df_disp_cols)
            continue

        # Match to otn_satellite_tags by serial_number
        match_by_code_df = subset_otn_sat_tag_df.loc[subset_otn_sat_tag_df['collectornumber'].astype(str) == str(row['serial_number'])]
        if not match_by_code_df.empty:
            display(HTML(f'<h4>Found possible matching tag(s) and related animal(s) by serial_number number only:</h4>'))
            show_match_widgets(engine, match_by_code_df, row["tag_uuid"], match_df_disp_cols)
            continue

        display(HTML(f'<h4>No possible matching OTN tag found by ptt or serial_number number. Please confirm these tags has been loaded into OTN Node. Or manually search for matching catalognumber and Save the match.</h4>'))
        catalognumber_text = widgets.Text(
            value='',
            placeholder='OTN tag catalognumber',
            description='catalognumber:',
            style={'description_width': 'initial'},
            layout=widgets.Layout(width='500px')
        )
        manual_submit_btn = widgets.Button(
            description='Save',
            button_style='primary'
        )
        manual_submit_btn.on_click(partial(do_match, engine, catalognumber_text, row["tag_uuid"]))
        display(catalognumber_text)
        display(manual_submit_btn)

    return subset_otn_sat_tag_df


def show_match_widgets(engine:Engine, match_df: pd.DataFrame, tag_ref: str, disp_cols: List[str]):
    print('Please select OTN tag catalognumber and click the button Save to database.')
    show_df(match_df[disp_cols], save_as_file=f'{tag_ref}_match.csv', show_all_rows=True)
    otn_sat_tag_dropdown = Dropdown(options=match_df['tag_catalognumber'].tolist())
    submit_btn = widgets.Button(description="Save", button_style='primary')
    submit_btn.on_click(partial(do_match, engine, otn_sat_tag_dropdown, tag_ref))
    display(otn_sat_tag_dropdown)
    display(submit_btn)


def get_existing_tag_mapping(engine: Engine, tag_ref: str) -> dict:
    """Get the full mapping record for a given tag_ref from the mapping table."""
    with engine.connect() as conn:
        query = text(f"""
            SELECT tag_ref, catalognumber, last_updated, auto_match
            FROM {TAG_REF_CATALOGNUMBER_MATCH_TABLE} 
            WHERE tag_ref = :tag_ref
        """)
        result = conn.execute(query, {"tag_ref": tag_ref}).mappings().first()
    return dict(result) if result else {}


def do_remove_match(engine: Engine, catalognumber: str, tag_ref: str, remove_btn: Button=None) -> None:
    '''
    Remove matching record from obis.vendor_ref_otn_catalognumber_match table
    '''
    with engine.begin() as conn:
        # Option 1: Remove by both tag_ref and catalognumber
        delete_query = text(f"""
            DELETE FROM {TAG_REF_CATALOGNUMBER_MATCH_TABLE} 
            WHERE tag_ref = :tag_ref AND catalognumber = :catalognumber
        """)
        result = conn.execute(delete_query, {
            "tag_ref": tag_ref,
            "catalognumber": catalognumber
        })

        if result.rowcount > 0:
            print(f"Removed mapping: tag_ref='{tag_ref}' with catalognumber='{catalognumber}'")
        else:
            print(f"No mapping found for tag_ref='{tag_ref}' with catalognumber='{catalognumber}'")
    remove_btn.description = 'Removed'
    remove_btn.button_style = 'success'
    remove_btn.disabled = True

def do_match(engine: Engine, widget: Any, tag_ref: str, submit_btn: Button):
    '''
    Upsert into obis.vendor_ref_otn_catalognumber_match table
    '''
    all_otn_sat_tags = get_all_otn_sat_tags(engine)['tag_catalognumber'].tolist()
    if widget.value not in all_otn_sat_tags:
        print(f'catalognumber: {widget.value} is not found in {OTN_SATELLITE_TAGS_TABLE}. Please try again.')
        widget.value = f'{widget.value} is not found - try again'
        return

    with engine.begin() as conn:
        upsert_query = text(f"""
            INSERT INTO {TAG_REF_CATALOGNUMBER_MATCH_TABLE} (tag_ref, catalognumber, last_updated, auto_match)
            VALUES (:tag_ref, :catalognumber, CURRENT_TIMESTAMP, :auto_match)
            ON CONFLICT (tag_ref) 
            DO UPDATE SET 
                catalognumber = EXCLUDED.catalognumber,
                last_updated = CURRENT_TIMESTAMP,
                auto_match = EXCLUDED.auto_match
        """)
        conn.execute(upsert_query, {
            "tag_ref": tag_ref,
            "catalognumber": widget.value,
            "auto_match": False  # Set to True if auto-matched, False if manual
        })
        print(f"Mapped: tag_ref='{tag_ref}' with catalognumber='{widget.value}'")

    submit_btn.description = 'Saved'
    submit_btn.button_style = 'success'
    submit_btn.disabled = True
    widget.disabled = True

def extract_deployments(program: str, cid: str, input_path: str, mdb_path: str='', verbose: bool=False) -> dict[str, pd.DataFrame]:
    """
    Extract deployments table from <cid>.mdb (Access DB)

    Args:
        program: program ID
        cid: Collection ID
        input_path: Path to the directory containing the <cid>.mdb file
        verbose: If True, print additional information during execution

    Returns:
        Dictionary containing DataFrames with deployment data, typically including
        tables like 'deployments', 'sensors', or other related tables from the Access DB
    """
    mdb_file = cid + '.mdb'
    table = 'deployments'
    cid_mdb, deployment_df = extract_table_from_mdb(get_path_from_strings([input_path, program, f'{program}_{cid}', 'mdb']), mdb_file, table, mdb_path, verbose)
    show_df(deployment_df, f'{cid}_deployment_df', True)
    return cid_mdb, deployment_df

def extract_tacks(program: str, cid: str, input_path: str, exclude_tag_ref: list[str], mdb_path:str='', verbose: bool=False) -> tuple[str, pd.DataFrame]:
    """
    Extract tracks data (diag table) from <cid>.mdb (Access DB) and filter out excluded tags

    Args:
        program: program ID
        cid: Collection ID for the Access database file
        input_path: Path to the directory containing the <cid>.mdb file
        exclude_tag_ref: List of tag references to exclude from the extracted tracks
        verbose: If True, print additional information during execution

    Returns:
        Tuple of .mdb file and dataFrame of all tracks excluding specified tags
    """
    mdb_file = cid + '.mdb'
    table = 'diag'
    mdb_file, tracks_df = extract_table_from_mdb(get_path_from_strings([input_path, program, f'{program}_{cid}', 'mdb']), mdb_file, table, mdb_path, verbose)
    tracks_df = tracks_df[~tracks_df['REF'].isin(exclude_tag_ref)]
    tracks_min_max_date_df = tracks_df.groupby('REF', group_keys=False).apply(partial(keep_min_max, column='D_DATE'))
    print(f'Showing min and max dates rows in the "diag" table for each REF ({tracks_min_max_date_df.shape[0]} out of {tracks_df.shape[0]}) rows,')
    show_df(tracks_min_max_date_df, f'{cid}_tracks_min_max_date_df', True)
    return mdb_file, tracks_df

def keep_min_max(dataframe: pd.DataFrame, column: str) -> pd.DataFrame:
    """
    Keep rows where a column equals its minimum or maximum value within the DataFrame.

    Args:
        dataframe: Input DataFrame
        column: Name of the column to evaluate min/max on

    Returns:
        DataFrame containing only rows where the specified column
    """
    min_date = dataframe[column].min()
    max_date = dataframe[column].max()
    return dataframe[dataframe[column].isin([min_date, max_date])]

def export_for_kepler(cid: str, tracks_df: pd.DataFrame, subset_tags: list[str] = []) -> pd.DataFrame:
    """
    Export animal tracking data to a format compatible with Kepler.gl visualization.

    This function processes and exports telemetry/tracking data for use in Kepler.gl,
    an open-source geospatial data visualization tool. The exported file can be
    directly loaded into Kepler.gl for interactive mapping and temporal analysis.

    Args:
        cid (str): Collection ID.
        tracks_df (pd.DataFrame): DataFrame containing tag location data
    Returns: tracks_subset
    """
    filename = f"{cid}_tracks_{datetime.now().strftime('%Y%m%d')}.csv"
    tracks_subset = tracks_df[['REF', 'D_DATE', 'LAT', 'LON']].copy().rename(columns={
        'REF': 'tag_ref',
        'D_DATE': 'date_time'
    })
    tracks_subset['date_time'] = pd.to_datetime(
        tracks_subset['date_time'],
        format='%m/%d/%y %H:%M:%S',
        errors='coerce'
    )
    if subset_tags:
        tracks_subset = tracks_subset[tracks_subset['tag_ref'].isin(subset_tags)]
    show_df(tracks_subset, filename, True)
    return tracks_subset


def extract_table_from_mdb(input_path: str, mdb_file: str, table: str, mdb_path: str='', verbose=False) -> Tuple[str, pd.DataFrame]:
    """
    Extract a table from an .mdb file using mdbtools on Windows.
    """
    mdb_full_path = os.path.join(input_path, mdb_file)

    if not os.path.exists(mdb_full_path):
        raise FileNotFoundError(f"{mdb_file} is not found in: {input_path}")

    if verbose:
        print(f"Exporting table '{table}' from {mdb_file}...")

    # Create temp file
    with tempfile.NamedTemporaryFile(mode='w+', suffix='.csv', delete=False) as temp_csv:
        temp_csv_path = temp_csv.name

    # Export table to CSV
    with open(temp_csv_path, 'w', newline='', encoding='utf-8') as csv_file:
        # Construct the command
        mdb_export_cmd = os.path.join([mdb_path, 'mdb-export']) if mdb_path else 'mdb-export'
        cmd = [mdb_export_cmd, mdb_full_path, table]

        # Print the full command
        print(f"Running command: {' '.join(cmd)}")

        # Run the command
        subprocess.run(cmd, stdout=csv_file, check=True)

    # Read CSV into DataFrame
    df = pd.read_csv(temp_csv_path)

    # Clean up
    os.unlink(temp_csv_path)

    return (mdb_file, df)


def create_smru_qc_config(
        upload_mode:str,
        program: str,
        cid: str,
        deployment_df: pd.DataFrame,
        drop_ids: list[str],
        otn_collectioncode: str,
        qc_input_path: str,
        qc_output_path: str,
        mdb_tables_path: str,
        user: str,
        password: str,
        timeout: int=180,
        download: bool=True,
        time_step: int = 3,
        common_name: str = None,
        species: str = None,
        release_site: str = None,
        state_country: str = None,
        notebook_base_url: str = '',
        verbose=False
) -> list:
    """
    Create a configuration file for smru_qc with customizable parameters.

    Args:
        program (str): The program name for the QC configuration
        upload_mode (str): nrt or delay
        cid (str): Collection/collaboration identifier
        deployment_df (pd.DataFrame): vendor deployment dataframe.
        drop_ids (list[str]): List of drop/tag IDs to process
        otn_collectioncode (str): OTN collection code identifier
        qc_input_path (str): Directory path containing input data files
        qc_output_path (str): Directory path for QC output files
        mdb_tables_path (Path): .mdb file path
        user (str): Username for database authentication
        password (str): Password for database authentication
        timeout (int, optional): Time step interval in hours. Defaults to 180 (seconds).
        download (bool, optional): download or not.
        time_step (int, optional): Time step interval in hours. Defaults to 3.
        common_name (Optional[str], optional): Common name of the species. Defaults to None.
        species (Optional[str], optional): Scientific species name. Defaults to None.
        release_site (Optional[str], optional): Release location. Defaults to None.
        state_country (Optional[str], optional): State or country of release. Defaults to None.
        notebook_base_url (Optional[str], optional): Notebook base URL.

    Returns:
        List containing the configuration template
    """
    drop_ids_file = f'exclude_tags.csv'
    meta_file = None
    first_loc_type = deployment_df['LOC_TYPE'].iloc[0]
    if first_loc_type.upper() == 'G':
        proj = '+proj=merc +ellps=WGS84 +units=km +no_defs'
    elif first_loc_type.upper() == 'K':
        proj = '+proj=stere +lat_0=-90 +lat_ts=-71 +lon_0=100 +k=1 +ellps=WGS84 +units=km +no_defs'
    else:
        proj = None  # or a default projection

    if not proj:
        proj = '+proj=stere +lat_0=-90 +lat_ts=-71 +lon_0=100 +k=1 +ellps=WGS84 +units=km +no_defs'
        display(HTML(f'<h3 style="margin: 0; color: red;">Can not determine projection type from WC deployment table:\n Setting to default {proj}</h3>'))
        show_df(deployment_df, 'vendor_deployment_df.csv')

    project_id = build_project_id_smru(program, cid)
    if upload_mode == 'nrt':
        config_file_json = f'config_{cid}.json'
        if (not user) or (not password):
            display(HTML(f'<h3 style="margin: 0; color: red;">Near real-time configuration requires SUMR user and password.</h3>'))
    elif upload_mode == 'delay':
        config_file_json = f'config_{cid}_{upload_mode}.json'
        deployment_meta_file_for_argosqc, deployments_for_argosqc_df = export_deployment_for_argosqc(program, cid,
                                                                              deployment_df,
                                                                              qc_input_path,
                                                                              notebook_base_url)
        deployments_for_argosqc_df['state_city'] = state_country
        deployments_for_argosqc_df['common_name'] = common_name
        deployments_for_argosqc_df['species'] = species
        deployments_for_argosqc_df['release_site'] = release_site
        meta_file = deployment_meta_file_for_argosqc
    else:
        raise ValueError(f'Invalid upload_mode: "{upload_mode}". Expected "nrt" or "delay".')

    smru_qc_config = [
        {
            "setup": {
                "program": program,
                "data.dir": f'{qc_input_path}/{program}/{project_id}/mdb',
                "meta.file": meta_file,
                "maps.dir": f"{qc_output_path}/{program}/{project_id}/maps",
                "diag.dir": f"{qc_output_path}/{program}/{project_id}/diag",
                "output.dir": f"{qc_output_path}/{program}/{project_id}",
                "return.R": verbose
            },
            "harvest": {
                "download": download,
                "cid": cid,
                "smru.usr": user,
                "smru.pwd": password,
                "timeout": timeout,
                "dropIDs": f'{qc_input_path}/{program}/{project_id}/{drop_ids_file}',
                "p2mdbtools": mdb_tables_path
            },
            "model": {
                "model": "crw",
                "vmax": 3,
                "time.step": time_step,
                "proj": proj,
                "reroute": True,
                "dist": 500,
                "barrier": None,
                "buffer": 0.5,
                "centroids": True,
                "cut": False,
                "min.gap": 72,
                "QCmode": "nrt",
                "pred.int": 12
            },
            "meta": {
                "otn_collectioncode": otn_collectioncode,
                "common_name": common_name,
                "species": species,
                "release_site": release_site,
                "state_country": state_country
            }
        }
    ]
    qc_config_file = get_path_from_strings([qc_input_path, program, f'{program}_{cid}', config_file_json])
    with open(qc_config_file, 'w') as f:
        json.dump(smru_qc_config, f, indent=2, ensure_ascii=False)
    exclude_tags_file = get_path_from_strings([qc_input_path, program, f'{program}_{cid}', drop_ids_file])
    with open(exclude_tags_file, 'w') as f:
        f.write('\n'.join(drop_ids))
    upload_url = os.path.join(notebook_base_url, qc_input_path, program, f'{program}_{cid}')
    relative_path = f'{qc_input_path}/{program}/{project_id}'
    html_messages = {
        'found':  [
            HTML(f'<h3 style="margin: 0; color: blue;">Generated ArgosQC config files: {config_file_json} and {drop_ids_file}</h3>'),
            HTML(f'<a href="{upload_url}" target="_blank">Click here to review or modify config files in a new tab.</a>')
        ],
        'missing': [
            HTML(f'<h3 style="margin: 0; color: red;">No Argos config files found in {qc_input_path}. Please contact OTN data team for assistant.</h3>')
        ]
    }
    check_file_exists(relative_path, config_file_json, html_messages, upload_url, False, False)

    display(HTML(f'''<p>
        <span style="font-size:25px;"><i class="fa fa-flip-horizontal">🐟</i></span>
        <span style="font-size:20px;">~ Paste this into issue: </span>
        <span style="font-size:20px; color:#392696">smru_qc config file is written to: {Path(qc_config_file).as_posix()}</span>
    </p>'''))
    return [qc_config_file, exclude_tags_file]


def build_project_id_smru(program: str, cid: str) -> str:
    """
    Build a project ID from program, collaborator email, and common name.
    Args:
        program: The program name
        cid: CID of the project
    Returns:
        Formatted project ID string: {program}_{cid}
    """
    project_id = f'{program}_{cid}'
    return project_id


def read_ssmoutput(ssmoutput_folder: str) -> Tuple[pd.DataFrame, str]:
    ssmoutput_files = get_files_by_pattern(ssmoutput_folder, '*ssmoutputs*.csv')
    if not ssmoutput_files:
        print(f'No SSM output file found in {ssmoutput_folder}')
        return pd.DataFrame(), None

    ssmoutputs_df = pd.read_csv(ssmoutput_files[0])
    ssmoutputs_df = ssmoutputs_df[['ref', 'date', 'lat', 'lon']].copy().rename(columns={
        'ref': 'tag_ref',
        'date': 'date_time'
    })
    ssmoutputs_df['date_time'] = pd.to_datetime(
        ssmoutputs_df['date_time'],
        dayfirst=True,
        errors='coerce'
    )
    return ssmoutputs_df, ssmoutput_files[0]


def extract_ssmoutput_tracks(engine: Engine, program: str, cid: str, qc_output_path: str, subset_tags: list[str]=[], verbose=False) -> pd.DataFrame:
    ssmoutput_folder = get_path_from_strings([qc_output_path, program, f'{program}_{cid}'])
    ssmoutputs_df, _ = read_ssmoutput(ssmoutput_folder)

    if subset_tags:
        ssmoutputs_df = ssmoutputs_df[ssmoutputs_df['tag_ref'].isin(subset_tags)]

    # Merge with tag_ref_catalognumber_match
    all_tag_ref_catalognumber_df = get_all_tag_ref_catalognumber_match_df(engine)
    ssmoutputs_df = ssmoutputs_df.merge(
        all_tag_ref_catalognumber_df,
        on='tag_ref',
        how='left'
    )
    filename = f"{cid}_qced_telemetry_{datetime.now().strftime('%Y%m%d')}.csv"
    ssmoutputs_df.to_csv(os.path.sep.join([str(ssmoutput_folder), filename]), index=False)
    display(HTML(f'''<p>
        <span style="font-size:25px;"><i class="fa fa-flip-horizontal">🐟</i></span>
        <span style="font-size:20px;">~ Click CSV button to download and attach "{filename}" to the Gitlab issue.</span>
    </p>'''))

    show_df(ssmoutputs_df, f"{cid}_qced_telemetry_{datetime.now().strftime('%Y%m%d')}.csv", True)

    return ssmoutputs_df


def get_all_tag_ref_catalognumber_match_df(engine: Engine) -> pd.DataFrame:
    """Get all rows from the tag_ref/catalognumber match table as a DataFrame."""
    with engine.connect() as conn:
        match_df = pd.read_sql(text(f"""
            SELECT tag_ref, catalognumber
            FROM {TAG_REF_CATALOGNUMBER_MATCH_TABLE}
        """), conn)
    return match_df


def run_smru_qc(r_executable: str, config_file: str, argosqc_r_script = 'r_nrt/run_ArgosQC_smru_qc.R'):
    is_rscript = 'rscript' in r_executable.lower() or r_executable.lower() == 'rscript'

    if is_rscript:
        # Rscript: script and args directly
        cmd = [r_executable, argosqc_r_script, config_file]
    else:
        # R: use --vanilla -f script.R --args
        cmd = [
            r_executable,
            '--vanilla',
            '-f', argosqc_r_script,
            '--args', config_file
        ]

    print(f"Running ArgosQC: {' '.join(cmd)}")

    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1
    )

    # Read stdout and stderr in real-time
    while True:
        stdout_line = process.stdout.readline()
        if stdout_line:
            print(f"{stdout_line}", end='')
            sys.stdout.flush()

        stderr_line = process.stderr.readline()
        if stderr_line:
            print(f"{stderr_line}", end='')
            sys.stderr.flush()

        if process.poll() is not None:
            # Read any remaining output
            remaining_stdout = process.stdout.read()
            if remaining_stdout:
                print(f"{remaining_stdout}", end='')

            remaining_stderr = process.stderr.read()
            if remaining_stderr:
                print(f"{remaining_stderr}", end='')
            break

    if process.returncode == 0:
        print(f"ArgosQC completed successfully!")
    else:
        print(f"ArgosQC failed with return code: {process.returncode}")


def export_deployment_for_argosqc(program: str, cid: str, deployment_df: pd.DataFrame, qc_input_path: str, notebook_base_url: str) -> Tuple[str, pd.DataFrame]:
    """
    Transform vendor metadata into ArgosQC required format.

    Args:
        program: The program name
        cid: CID of the project
        deployment_df: DataFrame containing deployment metadata from vendor
        qc_input_path: File path where QC input data should be written
        notebook_base_url: Base URL for notebook server links

    Returns:
        Exported deployment metadata file name
    """
    na_columns = ['common_name', 'age_class', 'sex', 'length', 'estimated_mass', 'actual_mass',  'state_country']
    column_mapping = {
        'sattag_program': 'GREF',
        'device_id': 'REF',
        'ptt': 'ptt',
        'body': 'serial_number',
        'device_wmo_ref': 'WMO',
        'tag_type': 'PARMS',
        'species': 'SPECIES',
        'release_site': 'LOCATION',
        'release_date': 'ON_DATE',
        'recovery_date': 'OFF_DATE',
        'release_latitude': 'HOME_LAT',
        'release_longitude': 'HOME_LON',
    }
    deployments_for_argosqc_df = deployment_df[list(column_mapping.values())].copy()

    # Rename columns from mapping values to keys
    deployments_for_argosqc_df = deployments_for_argosqc_df.rename(
        columns={v: k for k, v in column_mapping.items()})

    # Add NA columns with NaN values
    for col in na_columns:
        deployments_for_argosqc_df[col] = 'NA'

    date_columns = ['release_date', 'recovery_date']
    for col in date_columns:
        if col in deployments_for_argosqc_df.columns:
            # Convert from '06/20/22 00:00:00' to '2022-06-20T00:00:00Z'
            deployments_for_argosqc_df[col] = pd.to_datetime(deployments_for_argosqc_df[col], format='%m/%d/%y %H:%M:%S')
            deployments_for_argosqc_df[col] = deployments_for_argosqc_df[col].dt.strftime('%Y-%m-%dT%H:%M:%SZ')
            # Replace 'NaT' with empty string (will be converted to NA later)
            deployments_for_argosqc_df[col] = deployments_for_argosqc_df[col].replace('NaT', '')

    current_dir = os.path.dirname(__file__)
    relative_path = os.path.join(qc_input_path, program, f'{program}_{cid}')
    file_name = f'{cid}_deployment_meta_delay.csv'
    folder_path = os.path.join(os.path.dirname(current_dir), relative_path)
    upload_url = os.path.join(notebook_base_url, qc_input_path, program, f'{program}_{cid}')
    html_messages = {
        'found':  [
            HTML(f'<a href="{upload_url}" target="_blank">Click here to review {folder_path} in a new tab.</a>')
        ],
        'missing': [
            HTML(f'<h3 style="margin: 0; color: blue;">Generated deployment metadata {file_name} for ArgosQC from local .mdb.</h3>'),
            HTML(f'<a href="{upload_url}" target="_blank">Click here to review or modify {folder_path} in a new tab.</a>')
        ]
    }
    check_file_exists(relative_path, file_name, html_messages, upload_url, True, True)
    absolute_meta_file = os.path.join(folder_path, file_name)
    deployments_for_argosqc_df.to_csv(absolute_meta_file, index=False)
    return absolute_meta_file, deployments_for_argosqc_df


def show_argosqc_results(qc_output_path:str, notebook_base_url:str, program:str, cid:str)->None:
    """
    Display ArgosQC results in a Jupyter notebook with a clickable link to the output folder.

    This function constructs a URL to the ArgosQC output directory for a specific
    program and project, and displays it as an HTML link in the notebook.

    Args:
        qc_output_path: Base path to the QC output directory (relative to notebook server)
        notebook_base_url: Base URL of the Jupyter notebook server (e.g., 'http://localhost:8888')
        program: Program name (e.g., 'vc08')
        cid: Project CID (e.g., '12345')
        show_if_exists: If True, only display the link if the output directory exists.
                       If False, display the link regardless.
        html: If True, display HTML formatted output. If False, print plain text.
        return_url: If True, return the URL string instead of displaying it.

    Returns: None
    """
    current_dir = os.path.dirname(__file__)
    upload_url = os.path.join(notebook_base_url, qc_output_path, program, f'{program}_{cid}')
    relative_path = os.path.join(qc_output_path, program)
    folder_path = os.path.join(os.path.dirname(current_dir), relative_path)
    html_messages = {
        'found':  [
            HTML(f'<h3 style="margin: 0; color: blue;">ArgosQC results are found in {folder_path}/{program}_{cid}.</h3>'),
            HTML(f'<a href="{upload_url}" target="_blank">Click here open QC output folder.</a>')
        ],
        'missing': [
            HTML(f'<h3 style="margin: 0; color: red;">No ArgosQC results found. Please review step 6 Run ArgosQC output or contact OTN data team.</h3>')
        ]
    }
    check_file_exists(relative_path, f'{program}_{cid}', html_messages, upload_url, True, False)
    ssmoutput_folder = get_path_from_strings([qc_output_path, program, f'{program}_{cid}'])

    ssmoutputs_df, _ = read_ssmoutput(ssmoutput_folder)
    # Display summary ssmoutput
    summary_df = ssmoutputs_df.groupby('tag_ref').agg(
        row_count=('tag_ref', 'size'),
        min_datetime=('date_time', 'min'),
        max_datetime=('date_time', 'max'),
        min_lat=('lat', 'min'),
        max_lat=('lat', 'max'),
        min_lon=('lon', 'min'),
        max_lon=('lon', 'max'),
    ).reset_index()
    # Display summary ssmoutput at the end
    print('Summary of ssmoutput by tag_ref:')
    filename = f"{cid}_ssmoutput_summary_{datetime.now().strftime('%Y%m%d')}.csv"
    show_df(summary_df, filename, True)
