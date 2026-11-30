# Standard imports
import datetime
import json
import logging
import threading
import time
import uuid
from typing import Any, Union
import os
import re
import subprocess
import sys

# Non-standard imports
import icmplib
import requests
import wakeonlan

# Exhibitera imports
import exhibitera.common.config as ex_config
import exhibitera.common.files as ex_files
from exhibitera.common.protocol_router import client_prefix, protocol_version
import exhibitera.hub.config as hub_config
import exhibitera.hub.features.maintenance as ex_maintenance
import exhibitera.hub.tools as c_tools
import exhibitera.hub.features.projector_control as projector_control


class ComponentStatusManager:

    def __init__(self, category):

        self.category: str = category
        if self.category == "static":
            self.status = "STATIC"
        else:
            self.status = "OFFLINE"

        self.last_contact_datetime: Union[datetime.datetime, None] = None
        self.last_interaction_datetime: Union[datetime.datetime, None] = None
        self.timer_reference: Union[threading.Timer, None] = None

    def update_last_contact_datetime(self, interaction: bool = False):

        self.last_contact_datetime = datetime.datetime.now()

        if interaction:
            self.last_interaction_datetime = datetime.datetime.now()
            self.set_status("ACTIVE")
        else:
            self.set_status("ONLINE")

    def set_status(self, status: str):
        if self.status != status:
            hub_config.last_update_time = time.time()

        self.status = status
        self.start_timer(status)

    def expire_timer(self, mode: str):
        """When the timer expires, change the status and start a new timer, if needed."""

        if mode == "ACTIVE":
            self.set_status("ONLINE")
            self.start_timer("ONLINE")
        elif mode == "ONLINE":
            self.set_status("WAITING")
            self.start_timer("WAITING")
        elif mode == "WAITING":
            self.set_status("OFFLINE")

        return

    def start_timer(self, mode: str):
        timer_durations = {
            "ACTIVE": 10,
            "ONLINE": 30,
            "WAITING": 30
        }
        if mode in timer_durations:
            if self.timer_reference is not None and self.timer_reference.is_alive():
                self.timer_reference.cancel()
            self.timer_reference = threading.Timer(timer_durations[mode], self.expire_timer, args=[mode])
            self.timer_reference.daemon = True
            self.timer_reference.start()


class BaseComponent:
    """A basic Exhibitera component."""

    def __init__(self, id_: str, groups: list[str],
                 description: str | None = None,
                 ip_address: str | None = None,
                 last_contact_datetime: str = "",
                 mac_address: str | None = None,
                 maintenance_log: dict[str, Any] | None = None,
                 uuid_str: str = ""):

        now_date = datetime.datetime.now()

        if uuid_str == "":
            uuid_str = str(uuid.uuid4())

        self.id: str = id_
        self.groups: list[str] = groups
        self.uuid = uuid_str

        self.ip_address = ip_address
        self.mac_address = mac_address
        self.WOL_broadcast_address: str = "255.255.255.255"
        self.WOL_port: int = 9

        self.latency: Union[None, float] = None  # Latency between Hub and the device in ms
        self.reachable: bool = False  # Whether the device answered the latest latency check
        self.latency_timer: Union[threading.Timer, None] = None

        if last_contact_datetime == "" or last_contact_datetime == "None":
            self.last_contact_datetime = now_date
        else:
            self.last_contact_datetime = datetime.datetime.fromisoformat(last_contact_datetime)

        if maintenance_log is not None:
            self.maintenance_log = maintenance_log
        else:
            self.maintenance_log = {
                "current": {
                    "date": str(now_date),
                    "status": "On floor, not working",
                    "notes": ""
                },
                "history": []
            }

        self.config: dict[str, Any] = {"permissions": {},
                                       "app_name": "",
                                       "commands": [],
                                       "maintenance_status": ""
                                       }
        if description is not None:
            self.config["description"] = description
        else:
            self.config["description"] = hub_config.componentDescriptions.get(id_, "")

    def __repr__(self):
        return repr(f"[BaseComponent ID: {self.id} Groups: {self.groups} UUID: {self.uuid}]")

    def clean_up(self):
        """Stop any timers so the class instance can be safely removed."""

        if self.latency_timer is not None:
            self.latency_timer.cancel()

    def remove(self):
        """Remove the component from Hub tracking.

        If another ping is received, the component will be re-added.
        """

        self.clean_up()
        if isinstance(self, ExhibitComponent):
            hub_config.componentList = [x for x in hub_config.componentList if x.uuid != self.uuid]
        elif isinstance(self, Projector):
            hub_config.projectorList = [x for x in hub_config.projectorList if x.uuid != self.uuid]
        elif isinstance(self, WakeOnLANDevice):
            hub_config.wakeOnLANList = [x for x in hub_config.wakeOnLANList if x.uuid != self.uuid]
        path = ex_files.get_path(["components", self.uuid + '.json'], user_file=True)
        os.remove(path)

    def seconds_since_last_contact(self) -> float:
        """The number of seconds since the last successful contact with the component."""

        diff = datetime.datetime.now() - self.last_contact_datetime
        return diff.total_seconds()

    def update_last_contact_datetime(self):

        self.last_contact_datetime = datetime.datetime.now()
        hub_config.last_update_time = time.time()

    def poll_latency(self):
        """If we have an IP address, ping the host to measure its latency."""

        if hasattr(self, '_latency_thread') and self._latency_thread and self._latency_thread.is_alive():
            # Already running
            return

        def latency_loop():
            while True:
                try:
                    self._poll_latency_once()
                except Exception as e:
                    # Keep polling; a single failed check shouldn't stop latency monitoring
                    logging.error(f"{self.id}: latency check failed: {repr(e)}")
                time.sleep(10)

        self._latency_thread = threading.Thread(target=latency_loop)
        self._latency_thread.daemon = True
        self._latency_thread.start()

        self.latency_timer = threading.Timer(10, self.poll_latency)
        self.latency_timer.name = f"{self.id} latency timer"
        self.latency_timer.daemon = True
        self.latency_timer.start()

    def _poll_latency_once(self) -> None:
        """Helper function for poll_latency()"""

        if self.ip_address is None:
            return

        self.reachable, self.latency = ip_address_alive(self.ip_address)

    def get_maintenance_report(self) -> dict[str, Any]:
        """Return a summary of this component's maintenance status."""

        segments = ex_maintenance.segment_entries(self.maintenance_log["history"])
        summary = ex_maintenance.summarize_segments(segments)

        return {"date": self.maintenance_log["current"]["date"],
                "status": self.maintenance_log["current"]["status"],
                "notes": self.maintenance_log["current"]["notes"],
                "working_pct": summary["working"],
                "not_working_pct": summary["not_working"],
                "on_floor_pct": summary["on_floor"],
                "off_floor_pct": summary["off_floor"]}

    def get_active_groups(self) -> list[str]:
        """Return this component's groups, excluding any that were archived or deleted."""

        builtin_groups: tuple[str, ...] = ("Default",)

        valid = {group["uuid"] for group in (hub_config.group_list or [])}
        visible = [group for group in self.groups if group in builtin_groups or group in valid]

        return visible if visible else ["Default"]

    def get_dict(self) -> dict[str, Any]:
        """Return a dictionary representation of this component.

        Include only attributes that are likely to be the same if this component is restored at a later date.
        """

        return {
            "uuid": self.uuid,
            "id": self.id,
            "groups": self.groups,
            "description": self.config["description"],
            "last_contact_datetime": str(self.last_contact_datetime),
            "mac_address": self.mac_address,
            "maintenance_log": self.maintenance_log
        }

    def save(self):
        """Write the component to disk"""
        if ex_config.debug:
            print("Saving component to disk: ", self.id, self.uuid)
        path = ex_files.get_path(["components", self.uuid + '.json'], user_file=True)
        ex_files.write_json(self.get_dict(), path)


class ExhibitComponent(BaseComponent):
    """Holds basic data about a component in the exhibit"""

    def __init__(self, id_: str,
                 groups: list[str],
                 category: str = 'dynamic',
                 description: str | None = None,
                 last_contact_datetime: str = "",
                 maintenance_log: dict[str, Any] | None = None,
                 uuid_str: str = ""):

        # category='dynamic' for components that are connected over the network
        # category='static' for components added manually

        super().__init__(id_, groups,
                         description=description,
                         last_contact_datetime=last_contact_datetime,
                         maintenance_log=maintenance_log,
                         uuid_str=uuid_str)

        self.category = category
        self.helper_address: str = ""  # full IP and port of helper
        self.platform_details: dict = {}

        self.config["definition"] = ""
        self.config["app_id"] = "none"
        self.config["api_level"] = 0

        self.status_manager = ComponentStatusManager(category)

        if category != "static":
            self.update_configuration()
            self.poll_latency()
        else:
            self.config["app_id"] = 'static_component'
            self.last_contact_datetime = None

    def __repr__(self):
        return repr(f"[ExhibitComponent ID: {self.id} Group: {self.groups} UUID: {self.uuid}]")

    def update_last_contact_datetime(self, interaction: bool = False):

        super().update_last_contact_datetime()
        self.status_manager.update_last_contact_datetime(interaction=interaction)

    def set_helper_address(self, address: str):
        """Set the helper IP address, modifying it first, if necessary"""

        # If address includes 'localhost', '127.0.0.1', etc., replace it with the actual IP address
        # so that we can reach it.
        address = address.replace('localhost', self.ip_address)
        address = address.replace('127.0.0.1', self.ip_address)
        address = address.replace('::1', self.ip_address)

        if not address.startswith('http://'):
            address = 'http://' + address

        self.helper_address = address

    def current_status(self) -> str:
        """Return the current status of the component

        Options: [OFFLINE, SYSTEM ON, ONLINE, ACTIVE, WAITING, STATIC]
        """

        status = self.status_manager.status

        if status == "OFFLINE" and self.category == "dynamic" and self.reachable:
            return "SYSTEM ON"

        return status

    def update_configuration(self):
        """Update the component's configuration based on current exhibit configuration."""

        if hub_config.exhibit_configuration is None or self.category == 'static':
            return
        self.config["current_exhibit"] = hub_config.current_exhibit

        update_made = False
        # First check the exhibition modifications to see if we've changed this component
        component_config = next(
            (x for x in hub_config.exhibit_modifications["components"] if x["uuid"] == self.uuid),
            None
        )
        if component_config is not None and component_config.get("definition") is not None:
            if self.config["definition"] != component_config["definition"]:
                self.config["definition"] = component_config["definition"]
                update_made = True

        if not update_made:
            # If there are no modifications, find the component in the regular exhibition config
            component_config = next(
                (x for x in hub_config.exhibit_configuration["components"] if x["uuid"] == self.uuid),
                None
            )
            if component_config is not None and component_config.get("definition") is not None:
                if self.config["definition"] != component_config["definition"]:
                    self.config["definition"] = component_config["definition"]
                    update_made = True

        if update_made:
            hub_config.last_update_time = time.time()

    def queue_command(self, command: str):
        """Queue a command to be sent to the component on the next ping"""

        if self.category == "static":
            return

        if (command in ["power_on", "wake_display"]) and (self.mac_address is not None):
            self.wake_with_lan()
        elif command in ['shutdown', 'restart']:
            # Send these commands directly to the helper

            if self.helper_address == '' or self.helper_address is None:
                logging.error(f"{self.id}: error: {command} requested but helper address is blank.")
                if ex_config.debug:
                    print(f"{self.id}: error: {command} requested but helper address is blank.")
                return
            if ex_config.debug:
                print(f"{self.id}: command sent to helper: {command}")
            logging.info(f"{self.id}: command sent to helper: {command}")

            if self.config["app_id"] == 'third_party':
                # Core API
                endpoint = '/core/' + command
            else:
                # Exhibitera protocol, at the version this computer speaks
                version = protocol_version(self.config["api_level"])
                endpoint = client_prefix(version) + '/system/' + command

            requests.get(self.helper_address + endpoint)
        else:
            # Queue all other commands for the next ping
            if ex_config.debug:
                print(f"{self.id}: command queued: {command}")
            self.config["commands"].append(command)
            if ex_config.debug:
                print(f"{self.id}: pending commands: {self.config['commands']}")

    def wake_with_lan(self):
        """Send a magic packet waking the device."""

        if self.mac_address is not None:
            print(f"Sending wake on LAN packet to {self.id}")
            logging.info(f"Sending wake on LAN packet to {self.id}")
            try:
                wakeonlan.send_magic_packet(self.mac_address,
                                            ip_address=self.WOL_broadcast_address,
                                            port=self.WOL_port)
            except ValueError as e:
                print(f"Wake on LAN error for component {self.id}: {str(e)}")
                logging.error(f"Wake on LAN error for component {self.id}: {str(e)}")

    def get_dict(self) -> dict[str, Any]:
        """Return a dictionary representation of this component.

        Include only attributes that are likely to be the same if this component is restored at a later date.
        """

        the_dict = super().get_dict()
        the_dict["class"] = "ExhibitComponent"
        the_dict["category"] = self.category

        return the_dict


class WakeOnLANDevice(BaseComponent):
    """Hold basic information about a wake on LAN device and facilitate waking it"""

    def __init__(self, id_: str,
                 groups: list[str],
                 mac_address: str,
                 ip_address: str = None,
                 description: str | None = None,
                 last_contact_datetime: str = "",
                 maintenance_log: dict[str, Any] | None = None,
                 uuid_str: str = ""):

        super().__init__(id_, groups,
                         description=description,
                         ip_address=ip_address,
                         last_contact_datetime=last_contact_datetime,
                         mac_address=mac_address,
                         maintenance_log=maintenance_log,
                         uuid_str=uuid_str)

        self.WOL_broadcast_address = "255.255.255.255"
        self.WOL_port = 9

        self.config["permissions"]["power_on"] = True
        self.config["app_name"] = "wol_only"

        self.state = {"status": "UNKNOWN"}
        self.last_contact_datetime = datetime.datetime(2020, 1, 1)
        self.poll_latency()

    def __repr__(self):
        return repr(f"[WakeOnLANDevice ID: {self.id} Group: {self.groups} UUID: {self.uuid}]")

    def queue_command(self, cmd: str):

        """Wrapper function to match other exhibit components"""

        if cmd in ["power_on", "wake_display"]:
            self.wake()

    def wake(self):

        """Function to send a magic packet waking the device"""

        print(f"Sending wake on LAN packet to {self.id}")
        logging.info(f"Sending wake on LAN packet to {self.id}")
        try:
            wakeonlan.send_magic_packet(self.mac_address,
                                        ip_address=self.WOL_broadcast_address,
                                        port=self.WOL_port)
        except ValueError as e:
            print(f"Wake on LAN error for component {self.id}: {str(e)}")
            logging.error(f"Wake on LAN error for component {self.id}: {str(e)}")
        except OSError as e:
            print(f"Wake on LAN error for component {self.id}: {str(e)}")
            logging.error(f"Wake on LAN error for component {self.id}: {str(e)}")

    def update(self):

        """If we have an IP address, ping the host to see if it is awake"""

        if self.ip_address is None:
            self.state["status"] = "UNKNOWN"
            return

        is_alive, _ = ip_address_alive(self.ip_address)

        prior_status = self.state["status"]
        if is_alive:
            self.state["status"] = "SYSTEM ON"
            self.last_contact_datetime = datetime.datetime.now()
        elif self.seconds_since_last_contact() > 60:
            self.state["status"] = "OFFLINE"

        if prior_status != self.state["status"]:
            hub_config.last_update_time = time.time()


    def get_dict(self):
        """Return a dictionary representation of this component.

        Include only attributes that are likely to be the same if this component is restored at a later date.
        """

        the_dict = super().get_dict()
        the_dict["class"] = "WakeOnLANDevice"
        the_dict["WOL_broadcast_address"] = self.WOL_broadcast_address
        the_dict["WOL_port"] = self.WOL_port

        return the_dict


class Projector(BaseComponent):
    """Holds basic data about a projector."""

    def __init__(self,
                 id_: str,
                 groups: list[str],
                 ip_address: str,
                 connection_type: str,
                 description: str | None = None,
                 last_contact_datetime: str = "",
                 mac_address: str = None,
                 make: str = None,
                 maintenance_log: dict[str, Any] | None = None,
                 password: str = None,
                 uuid_str: str = ""):

        super().__init__(id_, groups,
                         description=description,
                         ip_address=ip_address,
                         last_contact_datetime=last_contact_datetime,
                         mac_address=mac_address,
                         maintenance_log=maintenance_log,
                         uuid_str=uuid_str)

        self.password = password  # Password to access PJLink
        self.connection_type = connection_type
        self.make = make

        self.last_contact_datetime = datetime.datetime(2020, 1, 1)

        self.config["permissions"] = {"sleep": True}
        self.config["app_name"] = "projector"

        self.state = {"status": "OFFLINE"}

        self.update()
        self.poll_latency()

    def __repr__(self):
        return repr(f"[Projector ID: {self.id} Group: {self.groups} UUID: {self.uuid}]")

    def update(self):

        """Contact the projector to get the latest state"""

        error = False
        try:
            connection = projector_control.pjlink_connect(self.ip_address, password=self.password)
            self.state["model"] = projector_control.pjlink_send_command(connection, "get_model")
            self.state["power_state"] = projector_control.pjlink_send_command(connection, "power_state")
            self.state["lamp_status"] = projector_control.pjlink_send_command(connection, "lamp_status")
            self.state["error_status"] = projector_control.pjlink_send_command(connection, "error_status")

            self.update_last_contact_datetime()
        except Exception as e:
            # print(e)
            error = True

        prior_status = self.state["status"]
        if error and (self.seconds_since_last_contact() > 60):
            self.state = {"status": "OFFLINE"}
        else:
            if self.state["power_state"] == "on":
                self.state["status"] = "ONLINE"
            else:
                self.state["status"] = "STANDBY"
        if prior_status != self.state["status"]:
            hub_config.last_update_time = time.time()

    def queue_command(self, cmd: str):
        """Function to spawn a thread that sends a command to the projector.

        Named "queue_command" to match what is used for exhibitComponents
        """

        print(f"Queuing command {cmd} for {self.id}")
        thread_ = threading.Thread(target=self.send_command,
                                   args=[cmd],
                                   name=f"CommandProjector_{self.id}_{str(time.time())}")
        thread_.daemon = True
        thread_.start()

    def send_command(self, cmd: str):
        """Connect to a PJLink projector and send a command"""

        # Translate commands for projector_control
        cmd_dict = {
            "shutdown": "power_off",
            "sleep_display": "power_off",
            "wake_display": "power_on"
        }

        try:
            connection = projector_control.pjlink_connect(self.ip_address, password=self.password)
            if cmd in cmd_dict:
                projector_control.pjlink_send_command(connection, cmd_dict[cmd])
            else:
                projector_control.pjlink_send_command(connection, cmd)

        except Exception as e:
            print(e)

    def get_dict(self):
        """Return a dictionary representation of this projector.

        Include only attributes that are likely to be the same if this projector is restored at a later date.
        """

        the_dict = super().get_dict()
        the_dict["class"] = "Projector"
        the_dict["ip_address"] = self.ip_address
        the_dict["password"] = self.password
        the_dict["connection_type"] = self.connection_type

        return the_dict


def load_components():
    """Load the components from disk"""

    path = ex_files.get_path(["components"], user_file=True)
    components = os.listdir(path)

    for component in components:
        if component.startswith('.'):
            continue  # Ignore .DS_store and similar
        comp_path = ex_files.get_path(["components", component], user_file=True)
        try:
            comp_dict = ex_files.load_json(comp_path)
        except json.JSONDecodeError:
            print("Bad component file detected. Removing and continuing")
            ex_files.delete_file(comp_path)
            continue
        if comp_dict is None:
            continue

        if comp_dict["class"] == "ExhibitComponent":
            add_exhibit_component(comp_dict["id"],
                                  comp_dict.get("groups", ["Default"]),
                                  category=comp_dict["category"],
                                  description=comp_dict.get("description", None),
                                  from_disk=True,
                                  last_contact_datetime=comp_dict.get("last_contact_datetime", ""),
                                  maintenance_log=comp_dict.get("maintenance_log", None),
                                  uuid_str=comp_dict["uuid"])
        elif comp_dict["class"] == "Projector":
            add_projector(comp_dict["id"],
                          comp_dict.get("groups", ["Default"]),
                          ip_address=comp_dict["ip_address"],
                          from_disk=True,
                          description=comp_dict.get("description", None),
                          last_contact_datetime=comp_dict.get("last_contact_datetime", ""),
                          maintenance_log=comp_dict.get("maintenance_log", None),
                          password=comp_dict.get("password", None),
                          uuid_str=comp_dict["uuid"])
        elif comp_dict["class"] == "WakeOnLANDevice":
            add_wake_on_lan_device(comp_dict["id"],
                                   comp_dict.get("groups", ["Default"]),
                                   comp_dict["mac_address"],
                                   ip_address=comp_dict.get("ip_address", None),
                                   from_disk=True,
                                   description=comp_dict.get("description", None),
                                   last_contact_datetime=comp_dict.get("last_contact_datetime", ""),
                                   maintenance_log=comp_dict.get("maintenance_log", None),
                                   uuid_str=comp_dict["uuid"])


def add_exhibit_component(this_id: str,
                          groups: list[str],
                          category: str = "dynamic",
                          description: str | None = None,
                          from_disk: bool = False,
                          last_contact_datetime: str = "",
                          maintenance_log: dict[str, Any] | None = None,
                          uuid_str: str = "") -> ExhibitComponent:
    """Create a new ExhibitComponent, add it to the apps_config.componentList, and return it.

    Set category="static" for static components.
    Set from_disk=True when loading a previously-created component to skip some steps.
    """

    component = ExhibitComponent(this_id, groups, category,
                                 description=description,
                                 last_contact_datetime=last_contact_datetime,
                                 maintenance_log=maintenance_log,
                                 uuid_str=uuid_str)
    if not from_disk:
        component.save()

    hub_config.componentList.append(component)
    hub_config.last_update_time = time.time()

    return component


def add_projector(this_id: str,
                  groups: list[str],
                  ip_address: str,
                  description: str | None = None,
                  from_disk: bool = False,
                  last_contact_datetime: str = "",
                  maintenance_log: dict[str, Any] | None = None,
                  password: str | None = None,
                  uuid_str: str = "") -> Projector:
    """Create a new Projector, add it to the apps_config.projectorList, and return it.

    Set from_disk=True when loading a previously-created projector to skip some steps.
    """

    projector = Projector(this_id,
                          groups,
                          ip_address, "pjlink",
                          password=password,
                          description=description,
                          last_contact_datetime=last_contact_datetime,
                          maintenance_log=maintenance_log,
                          uuid_str=uuid_str)
    if not from_disk:
        projector.save()

    hub_config.projectorList.append(projector)
    hub_config.last_update_time = time.time()

    return projector


def add_wake_on_lan_device(this_id: str,
                           groups: list[str],
                           mac_address: str,
                           description: str | None = None,
                           from_disk: bool = False,
                           ip_address: str | None = None,
                           last_contact_datetime: str = "",
                           maintenance_log: dict[str, Any] | None = None,
                           uuid_str: str = "") -> WakeOnLANDevice:
    """Create a new WakeOnLANDevice, add it to the hub_config.wakeOnLANList, and return it.

    Set from_disk=True when loading a previously-created component to skip some steps.
    """

    component = WakeOnLANDevice(this_id, groups, mac_address,
                                description=description,
                                ip_address=ip_address,
                                last_contact_datetime=last_contact_datetime,
                                maintenance_log=maintenance_log,
                                uuid_str=uuid_str)
    if not from_disk:
        component.save()

    hub_config.wakeOnLANList.append(component)
    hub_config.last_update_time = time.time()

    return component


def get_exhibit_component(component_uuid: str) -> ExhibitComponent | None:
    """Return a component with the given UUID or None if no such component exists"""

    component = next((x for x in hub_config.componentList if x.uuid == component_uuid), None)
    if component is None:
        # Try projector
        component = get_projector(component_uuid)

    if component is None:
        # Try wake on LAN
        component = get_wake_on_lan_component(component_uuid)

    return component


def get_projector(projector_uuid: str) -> Projector | None:
    """Return a projector with the given uuid or None if no such projector exists"""

    return next((x for x in hub_config.projectorList if x.uuid == projector_uuid), None)


def get_wake_on_lan_component(component_uuid: str) -> WakeOnLANDevice | None:
    """Return a WakeOnLan device with the given id or uuid, or None if no such component exists"""

    return next((x for x in hub_config.wakeOnLANList if x.uuid == component_uuid), None)


def poll_wake_on_lan_devices():
    """Ask every Wake on LAN device to report its status at an interval.
    """

    for device in hub_config.wakeOnLANList:
        new_thread = threading.Thread(target=device.update, name=f"Poll_WOL_{device.id}_{str(time.time())}")
        new_thread.daemon = True  # So it dies if we exit
        new_thread.start()

    hub_config.polling_thread_dict["poll_wake_on_LAN_devices"] = threading.Timer(30, poll_wake_on_lan_devices)
    hub_config.polling_thread_dict["poll_wake_on_LAN_devices"].daemon = True
    hub_config.polling_thread_dict["poll_wake_on_LAN_devices"].start()


def update_exhibit_component_status(data: dict[str, Any], ip: str):
    """Update an ExhibitComponent with the values in a dictionary."""

    if ip == "::1":
        ip = "localhost"

    component = get_exhibit_component(data.get("uuid", 'FAIL'))
    if component is None:  # This is a new uuid, so create the component
        this_uuid = data.get("uuid", str(uuid.uuid4()))
        this_id = data.get("id", "New Component " + this_uuid[0:8])

        component = add_exhibit_component(this_id, ["Default"], uuid_str=this_uuid)

    component.ip_address = ip
    if "helper_address" in data:
        component.set_helper_address(data["helper_address"])

    component.update_last_contact_datetime(interaction=data.get("currentInteraction", False))

    if "permissions" in data:
        permissions = data["permissions"]

        for key in permissions:
            component.config["permissions"][key] = permissions[key]
    if "notifications" in data:
        component.config["notifications"] = data["notifications"]
    else:
        if "notifications" in component.config:
            component.config.pop("notifications")
    if "platform_details" in data:
        if isinstance(data["platform_details"], dict):
            component.platform_details.update(data["platform_details"])
    if "exhibiteraAppID" in data:
        component.config["app_id"] = data["exhibiteraAppID"]

    if "api_level" in data:
        component.config["api_level"] = data["api_level"]


# Set once Linux refuses to let Hub ping by itself, so later checks go straight to the ping command
_use_system_ping = False


def ip_address_alive(ip_address: str) -> tuple[bool, float | None]:
    """Send a ping to the given IP address to see if it is alive.

    Return whether it replied and the round trip time in milliseconds.
    """

    global _use_system_ping

    if ip_address is None or ip_address == "":
        return False, None

    if _use_system_ping:
        return _system_ping(ip_address)

    try:
        ping = icmplib.ping(ip_address, privileged=False, count=1)
        return ping.is_alive, ping.avg_rtt
    except icmplib.exceptions.SocketPermissionError:
        if sys.platform.startswith("linux"):
            # Linux only lets programs ping without root if its net.ipv4.ping_group_range setting includes their
            # user, and a container or service restriction can prevent it too. Its own ping command is always
            # allowed, so use that instead.
            _use_system_ping = True
            return _system_ping(ip_address)
        _warn_cannot_ping()
    except icmplib.exceptions.NameLookupError:
        pass
    except Exception as e:
        print(f"ip_address_alive: an unknown exception occurred when pinging {ip_address}", e)

    return False, None


def _system_ping(ip_address: str) -> tuple[bool, float | None]:
    """Ping the given address once with Linux's ping command, which is allowed to ping when Hub isn't."""

    try:
        result = subprocess.run(["ping", "-c", "1", "-W", "1", "--", ip_address],
                                capture_output=True, text=True, timeout=3)
    except FileNotFoundError:
        _warn_cannot_ping()
        return False, None
    except subprocess.TimeoutExpired:
        return False, None

    if result.returncode == 0:
        match = re.search(r"time[=<]([\d.]+) ?ms", result.stdout)
        return True, float(match.group(1)) if match else None
    if "not permitted" in result.stderr.lower() or "permission denied" in result.stderr.lower():
        _warn_cannot_ping()
    return False, None


def _warn_cannot_ping():
    """Warn, once, that Hub can't check whether Wake on LAN devices are on."""

    if "wake_on_lan_privilege" in hub_config.notifications:
        return
    if sys.platform.startswith("linux"):
        print("Warning: to check the status of Wake on LAN devices, Hub must be able to ping them. Install the "
              "ping command, or allow pings with: sudo sysctl -w net.ipv4.ping_group_range=\"0 2147483647\"")
    else:
        print("Warning: to check the status of Wake on LAN devices, you must run Hub with administrator privileges.")
    logging.info("Hub can't ping, so it can't check Wake on LAN status")
    hub_config.notifications["wake_on_lan_privilege"] = True
