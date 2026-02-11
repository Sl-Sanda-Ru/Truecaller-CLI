#!/usr/bin/env python3
# coding: utf-8

import random
import os
import time
import sys
import json
from typing import Optional, Dict, Any, Tuple, Union

# Dependency Check
try:
    import requests
    import colorama
    import pyfiglet
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
except ModuleNotFoundError as e:
    sys.exit(f"[!] Missing dependency: {e.name}. Run: pip install -r requirements.txt")

# --- Constants ---
USER_AGENT = 'Truecaller/11.75.5 (Android;10)'
CLIENT_SECRET = 'lvc22mp3l1sfv6ujg83rd17btt'
BASE_URL_ACC = 'https://account-asia-south1.truecaller.com'
BASE_URL_SEARCH = 'https://search5-noneu.truecaller.com/v2/search'
AUTH_FILE = '.auth'

class Colors:
    """Handles terminal coloring."""
    colorama.init(autoreset=True)
    BRIGHT = colorama.Style.BRIGHT
    RED = BRIGHT + colorama.Fore.RED
    GREEN = BRIGHT + colorama.Fore.GREEN
    CYAN = BRIGHT + colorama.Fore.CYAN
    YELLOW = BRIGHT + colorama.Fore.YELLOW
    BLUE = BRIGHT + colorama.Fore.BLUE
    MAGENTA = BRIGHT + colorama.Fore.MAGENTA
    RESET = colorama.Style.RESET_ALL
    
    @staticmethod
    def random():
        return random.choice([
            Colors.BLUE, Colors.CYAN, Colors.GREEN, Colors.YELLOW, 
            Colors.RED, Colors.MAGENTA
        ])

class Utils:
    """Utility functions for UI and System."""
    @staticmethod
    def clear_screen():
        os.system('cls' if os.name == 'nt' else 'clear')

    @staticmethod
    def get_terminal_width():
        try:
            return os.get_terminal_size().columns
        except OSError:
            return 80

    @staticmethod
    def banner():
        Utils.clear_screen()
        font = random.choice(['basic', 'o8', 'graffiti', 'chunky', 'slant'])
        color = Colors.random()
        ascii_art = pyfiglet.figlet_format('Truecaller\nCLI', font=font, justify='center', width=Utils.get_terminal_width())
        print(f"\n\n{color}{ascii_art}\n")

    @staticmethod
    def spinner(message: str):
        chars = ['|', '/', '-', '\\']
        width = Utils.get_terminal_width()
        
        # Determine padding to center the spinner
        msg_len = len(message) + 4 # +4 for spinner char and spaces
        pad = (width - msg_len) // 2
        padding = " " * max(0, pad)

        print(f"{Colors.YELLOW}{padding}[*] {message}...", end='\r')
        
        for _ in range(15):
            for char in chars:
                sys.stdout.write(f'\r{padding}{Colors.YELLOW}[*] {message} {Colors.GREEN}{char}')
                sys.stdout.flush()
                time.sleep(0.1)
        print("") # Newline after spinner

class TruecallerAPI:
    """Handles all API interactions."""
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'content-type': 'application/json; charset=UTF-8',
            'accept-encoding': 'gzip',
            'user-agent': USER_AGENT,
            'clientsecret': CLIENT_SECRET
        })
        
        # Resilience: Retry strategy
        retries = Retry(total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
        self.session.mount('https://', HTTPAdapter(max_retries=retries))

    def _generate_device_payload(self, number: str, sequence: int) -> Dict:
        nums = '1234567890'
        return {
            'countryCode': '',
            'dialingCode': None,
            'installationDetails': {
                'app': {'buildVersion': 5, 'majorVersion': 11, 'minorVersion': 75, 'store': 'GOOGLE_PLAY'},
                'device': {
                    'deviceId': ''.join(random.choices(nums + 'abcdef', k=16)),
                    'language': 'en',
                    'manufacturer': 'Xiaomi',
                    'mobileServices': ['GMS'],
                    'model': 'M2010J19SG',
                    'osName': 'Android',
                    'osVersion': '10',
                    'simSerials': [''.join(random.choices(nums, k=19))]
                },
                'language': 'en',
                'sims': [{'imsi': ''.join(random.choices(nums, k=15)), 'mcc': '413', 'mnc': '2', 'operator': None}]
            },
            'phoneNumber': number,
            'region': 'region-2',
            'sequenceNo': sequence
        }

    def request_otp(self, number: str, method: str = 'sms') -> Tuple[bool, str]:
        endpoint = f'{BASE_URL_ACC}/v2/sendOnboardingOtp'
        sequence = 1 if method == 'call' else 2
        payload = self._generate_device_payload(number, sequence)

        try:
            resp = self.session.post(endpoint, json=payload, timeout=10)
            data = resp.json()
            if data.get('status') in [1, 9]:
                return True, data['requestId']
            return False, data.get('message', 'Unknown error')
        except Exception as e:
            return False, str(e)

    def verify_otp(self, number: str, request_id: str, otp: str) -> Tuple[bool, Union[str, Dict]]:
        endpoint = f'{BASE_URL_ACC}/v1/verifyOnboardingOtp'
        payload = {
            'countryCode': '',
            'dialingCode': None,
            'phoneNumber': number,
            'requestId': request_id,
            'token': otp
        }

        try:
            resp = self.session.post(endpoint, json=payload, timeout=10)
            data = resp.json()
            
            if data.get('status') == 11:
                return False, 'Invalid OTP'
            if data.get('suspended'):
                return False, 'Account suspended'
            if 'installationId' in data:
                return True, data['installationId']
            return False, data.get('message', 'Verification failed')
        except Exception as e:
            return False, str(e)

    def search_number(self, number: str, auth_token: str) -> Tuple[bool, Any]:
        params = {
            'q': number, 'countryCode': '', 'type': '4', 
            'locAddr': '', 'placement': 'SEARCHRESULTS,HISTORY,DETAILS', 
            'encoding': 'json'
        }
        # Create a temporary header update for this request only
        headers = self.session.headers.copy()
        headers['authorization'] = f'Bearer {auth_token}'

        try:
            resp = self.session.get(BASE_URL_SEARCH, headers=headers, params=params, timeout=10)
            if resp.status_code == 401:
                return False, "Unauthorized: Token expired"
            return True, resp.json()
        except Exception as e:
            return False, str(e)

class App:
    """Main Application Logic."""
    def __init__(self):
        self.api = TruecallerAPI()
        self.auth_data = self._load_auth()
        self.width = Utils.get_terminal_width()

    def _load_auth(self) -> Optional[Dict[str, str]]:
        if os.path.exists(AUTH_FILE):
            try:
                with open(AUTH_FILE, 'r') as f:
                    data = f.read().strip().split(',')
                    if len(data) >= 2:
                        return {'token': data[0], 'number': data[1]}
            except Exception:
                pass
        return None

    def _save_auth(self, token: str, number: str):
        with open(AUTH_FILE, 'w') as f:
            f.write(f"{token},{number}")
        self.auth_data = {'token': token, 'number': number}

    def _input(self, prompt: str) -> str:
        return input(f"{Colors.BRIGHT}>>> {prompt}: ").strip()

    def login_flow(self):
        Utils.banner()
        print(f"{Colors.CYAN}Login Required".center(self.width))
        
        while True:
            number = self._input("Enter phone number (e.g., +123456789)")
            if len(number) > 7 and number.startswith('+') and number[1:].isdigit():
                break
            print(f"{Colors.RED}Invalid format. Use international format with +")

        while True:
            method = self._input("Verification method (sms/call)").lower()
            if method in ['sms', 'call']:
                break
        
        success, req_id = self.api.request_otp(number, method)
        if not success:
            print(f"{Colors.RED}Error: {req_id}")
            input("Press Enter...")
            return

        print(f"{Colors.GREEN}OTP Sent to {number}")
        
        while True:
            otp = self._input("Enter OTP")
            if otp.isdigit(): 
                break
            
        success, result = self.api.verify_otp(number, req_id, otp)
        if success:
            print(f"{Colors.GREEN}Successfully logged in!")
            self._save_auth(result, number) # result is installationId here
            time.sleep(1)
        else:
            print(f"{Colors.RED}Login Failed: {result}")
            input("Press Enter...")

    def search_flow(self):
        if not self.auth_data:
            print(f"{Colors.RED}Please login first.")
            return

        print(f"{Colors.CYAN}Number Search".center(self.width))
        while True:
            number = self._input("Enter number to search (+1xxx...)")
            if len(number) > 7 and number.startswith('+') and number[1:].isdigit():
                break
            print(f"{Colors.RED}Invalid format.")

        success, data = self.api.search_number(number, self.auth_data['token'])
        
        if not success:
            print(f"{Colors.RED}Error: {data}")
            if "expired" in str(data).lower():
                os.remove(AUTH_FILE)
                self.auth_data = None
            input("Press Enter...")
            return

        self._display_results(data)
        input(f"\n{Colors.YELLOW}Press Enter to return...")

    def _display_results(self, data: Dict):
        try:
            if 'data' not in data or not data['data']:
                print(f"{Colors.RED}No data found.")
                return

            info = data['data'][0]
            print(f"\n{Colors.GREEN}" + "-"*40)
            
            if 'name' in info:
                print(f"{Colors.CYAN}Name: {Colors.RESET}{info['name']}")
            if 'gender' in info:
                print(f"{Colors.CYAN}Gender: {Colors.RESET}{info['gender']}")
            
            if 'phones' in info and info['phones']:
                phone = info['phones'][0]
                print(f"{Colors.CYAN}Carrier: {Colors.RESET}{phone.get('carrier', 'N/A')}")
                print(f"{Colors.CYAN}Type: {Colors.RESET}{phone.get('numberType', 'N/A')}")
                
            if 'internetAddresses' in info and info['internetAddresses']:
                email = info['internetAddresses'][0].get('id')
                print(f"{Colors.CYAN}Email: {Colors.RESET}{email}")
                
            print(f"{Colors.GREEN}" + "-"*40)
            
        except Exception as e:
            print(f"{Colors.RED}Error parsing results: {e}")

    def run(self):
        # Initial connection check
        Utils.spinner("Checking Internet Connection")
        try:
            requests.get('https://google.com', timeout=5)
        except requests.RequestException:
            sys.exit(f"{Colors.RED}[!] No Internet Connection.")

        # Main Event Loop
        while True:
            Utils.banner()
            if self.auth_data:
                print(f"{Colors.GREEN}Logged in as: {self.auth_data['number']}".center(self.width))
                print(f"\n{Colors.CYAN}1. Search Number")
                print(f"{Colors.CYAN}2. Re-Login")
                print(f"{Colors.RED}3. Exit")
                limit = 3
            else:
                print(f"{Colors.YELLOW}Not Logged In".center(self.width))
                print(f"\n{Colors.CYAN}1. Login")
                print(f"{Colors.RED}2. Exit")
                limit = 2

            choice = self._input("Select option")
            
            if not choice.isdigit():
                continue
                
            choice = int(choice)
            
            if self.auth_data:
                if choice == 1: self.search_flow()
                elif choice == 2: self.login_flow()
                elif choice == 3: sys.exit()
            else:
                if choice == 1: self.login_flow()
                elif choice == 2: sys.exit()

if __name__ == '__main__':
    try:
        app = App()
        app.run()
    except KeyboardInterrupt:
        print(f"\n{Colors.RED}Exiting...")
        sys.exit()