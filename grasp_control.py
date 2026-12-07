import select
import time

import rclpy
from action_msgs.msg import GoalStatus
from rclpy.action import ActionClient
from control_msgs.action import ParallelGripperCommand
from scservo_sdk import PortHandler
from scservo_sdk.scscl import scscl

# Servo targets and gripper settings
HOME, M1_TARGET, M2_TARGET = 291, 100.0, 100.0
IDS, SPEED = [1, 2], 100
JOINT = "robotiq_85_left_knuckle_joint"
OPEN, CLOSE = 0.0, 0.8

# Initialize ROS and hardware clients
rclpy.init()
node = rclpy.create_node("grasp_control")
gripper = ActionClient(node, ParallelGripperCommand,
                       "/robotiq_gripper_controller/gripper_cmd")
port = PortHandler("/dev/ttyACM0")
servo = scscl(port)


# Enable or disable motor torque
def torque(ID, on):
    result, error = servo.write1ByteTxRx(ID, 40, int(on))
    if result or error:
        raise RuntimeError(f"Motor {ID}: torque command failed")


# Move one servo to an angle
def move(ID, angle):
    pos = round(angle * 1023 / 300)
    servo.groupSyncWrite.clearParam()
    if not servo.SyncWritePos(ID, pos, 0, SPEED):
        raise RuntimeError(f"Motor {ID}: command setup failed")
    result = servo.groupSyncWrite.txPacket()
    servo.groupSyncWrite.clearParam()
    if result:
        raise RuntimeError(f"Motor {ID}: command failed")


# Read and check servo status
def feedback(targets):
    done = True
    for ID in IDS:
        d, result, error = servo.readTxRx(ID, 56, 11)
        if result or error or len(d) != 11:
            raise RuntimeError(f"Motor {ID}: feedback failed")

        p = int.from_bytes(d[0:2], "big")
        s = int.from_bytes(d[2:4], "big")
        l = int.from_bytes(d[4:6], "big")
        s = -(s & 32767) if s & 32768 else s
        l = -(l & 1023) if l & 1024 else l
        angle = p * 300 / 1023

        print(f"ID:{ID} Angle:{angle:.1f}° Speed:{s*300/1023:.1f}°/s "
              f"Load:{l/10:.1f}% Voltage:{d[6]/10:.1f}V "
              f"Temp:{d[7]}°C Async:{d[8]} Status:{d[9]} Moving:{d[10]}")

        if d[9]:
            raise RuntimeError(f"Motor {ID}: status error {d[9]}")
        if abs(angle - targets[ID]) > 2 or d[10]:
            done = False
    return done


# Wait until servos reach their targets
def wait_motion(targets):
    end = time.monotonic() + 15
    while not feedback(targets):
        if time.monotonic() > end:
            raise RuntimeError(f"Servo timeout: {targets}")
        time.sleep(0.15)


# Send a gripper position command
def gripper_goal(position, targets):
    goal = ParallelGripperCommand.Goal()
    goal.command.name = [JOINT]
    goal.command.position = [position]

    sent = gripper.send_goal_async(goal)
    rclpy.spin_until_future_complete(node, sent, timeout_sec=5)
    if not sent.done() or not sent.result().accepted:
        raise RuntimeError("Robotiq rejected or did not answer")

    result = sent.result().get_result_async()
    end = time.monotonic() + 30
    while not result.done():
        if time.monotonic() > end:
            raise RuntimeError("Robotiq timed out")
        rclpy.spin_once(node, timeout_sec=0.1)
        feedback(targets)

    response = result.result()
    r = response.result
    print(f"Robotiq: stalled={r.stalled}, reached_goal={r.reached_goal}, "
          f"status={response.status}, position={r.state.position}")
    return response


# Hold until Enter is pressed
def wait_release():
    targets = {1: M1_TARGET, 2: M2_TARGET}
    print("Holding. Press Enter to release.")
    while True:
        feedback(targets)
        if select.select([0], [], [], 0.5)[0]:
            input()
            return


port_open = False

try:
    # Open and configure hardware
    if not port.openPort():
        raise RuntimeError("Cannot open /dev/ttyACM0")
    port_open = True
    if not port.setBaudRate(1000000):
        raise RuntimeError("Cannot set FEETECH baud rate")
    if not gripper.wait_for_server(timeout_sec=10):
        raise RuntimeError("Robotiq action server unavailable")

    feedback({1: HOME, 2: HOME})
    input("Clear the mechanism, then press Enter: ")

    # Move servos home and open gripper
    for ID in IDS:
        torque(ID, True)

    move(1, HOME)
    move(2, HOME)
    wait_motion({1: HOME, 2: HOME})
    opened = gripper_goal(OPEN, {1: HOME, 2: HOME})
    if opened.status != GoalStatus.STATUS_SUCCEEDED or not opened.result.reached_goal:
        raise RuntimeError("Initial gripper opening not confirmed")

    # Repeat grasp cycles
    while True:
        input("\nPress Enter to grasp (Ctrl+C to quit): ")
        close = gripper_goal(CLOSE, {1: HOME, 2: HOME})
        r = close.result

        stalled = (
            close.status in (GoalStatus.STATUS_SUCCEEDED, GoalStatus.STATUS_ABORTED)
            and r.stalled and not r.reached_goal
        )

        if stalled:
            # Move motors in order, then hold and return home
            print("Stall detected: moving Motor 2, then Motor 1.")

            move(2, M2_TARGET)
            wait_motion({1: HOME, 2: M2_TARGET})
            move(1, M1_TARGET)
            wait_motion({1: M1_TARGET, 2: M2_TARGET})
            wait_release()

            move(2, HOME)
            wait_motion({1: M1_TARGET, 2: HOME})
            move(1, HOME)
            wait_motion({1: HOME, 2: HOME})

        elif close.status == GoalStatus.STATUS_SUCCEEDED and r.reached_goal:
            print("Gripper reached target; no stall reported.")
            input("Press Enter to open: ")
        else:
            raise RuntimeError("Unexpected Robotiq result")

        opened = gripper_goal(OPEN, {1: HOME, 2: HOME})
        if opened.status != GoalStatus.STATUS_SUCCEEDED or not opened.result.reached_goal:
            raise RuntimeError("Robotiq opening not confirmed")
        print("Cycle complete.")

finally:
    # Disable torque, close port, and stop ROS
    if port_open:
        for ID in IDS:
            try:
                torque(ID, False)
            except Exception as e:
                print(f"Motor {ID}: torque-off failed: {e}")
        port.closePort()
    node.destroy_node()
    rclpy.try_shutdown()
