import os
import sys
import json
import zipfile
import shutil
import getpass
import ssl
from requests.adapters import HTTPAdapter

# GLOBALS
LIST_ENDPOINT = "https://unifieddatalibrary.com/scs/v2/list?order=asc&path=/CommunityData/AGI/DataUpdate/&sort=id"
POST_ENDPOINT = "https://unifieddatalibrary.com/scs/download"

# This can be any writable folder
# INSTALL_DIR = "C:\\Users\\<?>\\DataUpdate"
INSTALL_DIR = "C:\\ProgramData\\AGI\\STK_ODTK 13"

TMP_NAME = "tmp"
CLEANUP_TMP = True

FILE_MAPPINGS = {
    "EOP-All-v1.1.txt": "DynamicEarthData\\",
    "GPSAlmanac.al3": "GPSAlmanacs\\",
    "GPSData.txt": "GPSAlmanacs\\",
    "LeapSecond.dat": "DynamicEarthData\\",
    "SEMFileListing.txt": "GPSAlmanacs\\",
    "SpaceWeather-All-v1.2.txt": "DynamicEarthData\\",
    "stkAllTLE.om": "Databases\\Satellite\\",
    "stkAllTLE.sd": "Databases\\Satellite\\",
    "stkAllTLE.tce": "Databases\\Satellite\\"}


class OSContextAdapter(HTTPAdapter):
    def init_poolmanager(self, connections, maxsize, block=..., **pool_kwargs):
        # force certs to use the OS Trust Store
        pool_kwargs["ssl_context"] = ssl.create_default_context()
        return super().init_poolmanager(connections, maxsize, block, **pool_kwargs)


def create_session(username, password):
    session = requests.Session()
    session.auth = HTTPBasicAuth(username, password)
    session.mount("https://", OSContextAdapter())
    return session


def fetch_folder_list(session, list_endpoint):
    resp = session.get(list_endpoint, headers={"Accept" : "application/json"})

    resp.raise_for_status()
    folders = sorted(
        [item["id"] for item in resp.json()],
        reverse=True
    )

    return folders


def download_folder(session, folder_name, dest_path, post_endpoint):
    payload = [
        folder_name
    ]

    header = {
        "Content-Type" : "application/json",
        "Accept" : "application/octet-stream"
    }

    resp = session.post(post_endpoint, json=payload, headers=header, stream=True)
    resp.raise_for_status()

    with open(dest_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)

    resp.close()


def unpack_folder(local_folder):
    # extract the zip
    unpacked_path = os.path.split(local_folder)[0]
    with zipfile.ZipFile(local_folder, "r") as z:
        for member in z.infolist():
            if member.is_dir():
                continue

            parts = member.filename.split("/")
            filename = parts[-1]

            if not filename:
                continue

            out_path = os.path.join(unpacked_path, filename)

            with z.open(member) as source, open(out_path, "wb") as target:
                target.write(source.read())

    # rename contents according to manifest
    manifest = read_manifest(os.path.join(unpacked_path, "manifest.txt"))
    for item in manifest["entries"]:
        src_path = os.path.join(unpacked_path, item["id"])
        dst_path = os.path.join(unpacked_path, item["fileName"])
        shutil.move(src_path, dst_path)

    return unpacked_path


def read_manifest(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def move_to_install(extracted_dir, install_dir, file_mappings: dict):
    # make sure the install location exists
    try:
        os.makedirs(install_dir, exist_ok=True)
    except PermissionError:
        print(f" Error: You don't have permission to write to '{install_dir}'")
        return False
    except OSError as e:
        print(f" Error: Unable to create or access '{install_dir}'. Details {e}")
        return False

    # move each file
    with os.scandir(extracted_dir) as entries:
        for entry in entries:
            if entry.is_file():
                if entry.name == "manifest.txt" or file_mappings.get(entry.name) is None:
                    continue

                source_path = entry.path
                target_dir = os.path.join(install_dir, file_mappings[entry.name])
                target_path = os.path.join(target_dir, entry.name)

                print(f" Moving '{entry.name}' to '{target_path}'")
                os.makedirs(target_dir, exist_ok=True)
                shutil.copy(source_path, target_path)

    return True


def display_header():
    print("========================================================")
    print(" UDL DATA UPDATE UTILITY")
    print("--------------------------------------------------------")
    print(" This command-line utility retrieves the daily data ")
    print(" package published to the UDL SCS by AGI, which contains")
    print(" the essential subset of the standard DataUpdate needed ")
    print(" for closed-network environments.")
    print("--------------------------------------------------------")


def cleanup_temp(tmp_folder):
    if CLEANUP_TMP:
        print(os.linesep + f" Deleting temporary folder: {tmp_folder} and it's contents.")
        shutil.rmtree(tmp_folder, ignore_errors=True)


def main():
    display_header()

    # create UDL session
    username = input(" UDL Username: ").strip()
    password = getpass.getpass(" UDL Password: ")
    session = create_session(username, password)

    # find the latest file
    print(os.linesep + " Retrieving list of daily folders ...")
    folder_list = fetch_folder_list(session, LIST_ENDPOINT)
    latest_folder = sorted(folder_list)[-1]

    # download the remote folder to a tmp folder
    tmp_dir = os.path.join(os.getcwd(), TMP_NAME)
    os.makedirs(tmp_dir, exist_ok=True)
    folder_local_path = os.path.join(tmp_dir, "tmp.zip")

    print(os.linesep + f" Downloading {latest_folder} to {tmp_dir} ...")
    download_folder(session, latest_folder, folder_local_path, POST_ENDPOINT)

    # extract/rename the files and validate the manifest
    print(os.linesep + " Unpacking contents ...")
    unpacked_folder = unpack_folder(folder_local_path)

    print(os.linesep + f" Moving to {INSTALL_DIR} ...")
    valid_move = move_to_install(unpacked_folder, INSTALL_DIR, FILE_MAPPINGS)

    # cleanup and close
    cleanup_temp(tmp_dir)
    if not valid_move:
        print(os.linesep + f" Failed to move unpacked content into {INSTALL_DIR}")
    else:
        print(os.linesep + f" Succesully unpacked and installed data in: {INSTALL_DIR}")


if __name__ == "__main__":
    try:
        import requests
        from requests.auth import HTTPBasicAuth
    except ImportError:
        print(" This tool requires the 'requests' package. Please install with:")
        print(" pip install requests")
        sys.exit(1)

    main()
