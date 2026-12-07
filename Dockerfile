FROM ros:jazzy-ros-base

SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ENV DEBIAN_FRONTEND=noninteractive
ARG KORTEX_REF=main
ARG BUILD_WORKERS=3

RUN apt-get update && apt-get install -y --no-install-recommends \
    git git-lfs build-essential cmake python3-venv python3-pip \
    python3-colcon-common-extensions python3-vcstool python3-rosdep \
    ros-jazzy-rmw-cyclonedds-cpp \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/kinova_ws
RUN mkdir -p src && git clone --branch "${KORTEX_REF}" \
    https://github.com/Kinovarobotics/ros2_kortex.git src/ros2_kortex \
    && vcs import src --skip-existing --input src/ros2_kortex/ros2_kortex.jazzy.repos \
    && vcs import src --skip-existing --input src/ros2_kortex/ros2_kortex-not-released.jazzy.repos

RUN source /opt/ros/jazzy/setup.bash \
    && (test -f /etc/ros/rosdep/sources.list.d/20-default.list || rosdep init) \
    && rosdep update \
    && apt-get update \
    && rosdep install --from-paths src --ignore-src --rosdistro jazzy -y \
    && rm -rf /var/lib/apt/lists/*

RUN source /opt/ros/jazzy/setup.bash \
    && colcon build --packages-up-to kortex_bringup kortex_driver \
        --parallel-workers "${BUILD_WORKERS}" \
        --cmake-args -DCMAKE_BUILD_TYPE=Release \
    && source install/setup.bash \
    && ros2 pkg prefix kortex_bringup \
    && ros2 interface show control_msgs/action/ParallelGripperCommand >/dev/null

COPY requirements.txt /tmp/feetech-requirements.txt
RUN python3 -m venv --system-site-packages /opt/feetech_env \
    && /opt/feetech_env/bin/pip install -r /tmp/feetech-requirements.txt

WORKDIR /root/feetech_control
COPY grasp_control.py .
RUN echo 'source /opt/ros/jazzy/setup.bash' >> /root/.bashrc \
    && echo 'source /opt/kinova_ws/install/setup.bash' >> /root/.bashrc
CMD ["bash"]
