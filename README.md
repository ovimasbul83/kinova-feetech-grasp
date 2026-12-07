# Kinova FEETECH grasp control

Control two FEETECH SCS0009 servos based on Robotiq 2F-85 gripper feedback.

## Hardware

- Kinova Gen3 (6 DOF), Robotiq 2F-85
- Ubuntu laptop with Docker, Ethernet to robot (192.168.1.10)
- URT-2 USB adapter, two SCS0009 servos (IDs 1, 2; 1 Mbps)
- 6 V / 4 A supply to URT-2 V1 and G


## 1. Build

Install Docker and extract or clone the repo into `~/feetech_control`.

```bash
cd ~/feetech_control
docker build -t kinova-feetech:jazzy .
```

## 2. Kinova (terminal 1)

```bash
docker run -it --name kinova-integrated-grasp \
  --network host kinova-feetech:jazzy
```

Inside Docker:

```bash
source /opt/ros/jazzy/setup.bash
source /opt/kinova_ws/install/setup.bash

ros2 launch kortex_bringup gen3.launch.py \
  robot_ip:=192.168.1.10 dof:=6 \
  gripper:=robotiq_2f_85 launch_rviz:=false
```

## 3. FEETECH (terminal 2)

```bash
ls /dev/ttyACM*
docker run -it --name feetech-control --network host \
  --device=/dev/ttyACM0:/dev/ttyACM0 \
  -v "$HOME/feetech_control:/root/feetech_control" \
  kinova-feetech:jazzy
```

Inside Docker:

```bash
source /opt/ros/jazzy/setup.bash
source /opt/kinova_ws/install/setup.bash
cd ~/feetech_control
python3 -m venv --system-site-packages grasp_env
source grasp_env/bin/activate
pip install -r requirements.txt

ros2 action list -t
ros2 control list_controllers
```

## 4. Test gripper

Open:

```bash
ros2 action send_goal /robotiq_gripper_controller/gripper_cmd \
  control_msgs/action/ParallelGripperCommand \
  "{command: {name: ['robotiq_85_left_knuckle_joint'], position: [0.0]}}" --feedback
```

Close:

```bash
ros2 action send_goal /robotiq_gripper_controller/gripper_cmd \
  control_msgs/action/ParallelGripperCommand \
  "{command: {name: ['robotiq_85_left_knuckle_joint'], position: [0.8]}}" --feedback
```

Test empty closure and with an object. Check `stalled` and `reached_goal`. Open again before running.

## 5. Run

```bash
python grasp_control.py
```

- Home: 291° for both servos.
- Enter: close Robotiq.
- Stall detected: motor 2 then motor 1 to 100°.
- Enter: return home and open gripper.
- Ctrl+C: exit.

## Restart existing containers

```bash
docker start kinova-integrated-grasp
docker exec -it kinova-integrated-grasp bash
```

Repeat the source and launch commands in step 2.

```bash
docker start feetech-control
docker exec -it feetech-control bash
```




## References

- [ROS 2 Kortex](https://github.com/Kinovarobotics/ros2_kortex)
- [FEETECH SDK](https://github.com/ftservo/FTServo_Python)
