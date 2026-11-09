# Both build args come from the Isaac Sim environment record through container/.env (written by `make` from
# ise/exts/amt.dtp.ise/config/isaac-sim.toml): the base image's tag, and the major.minor line that names Isaac Sim's
# per-user config folder and its asset root. No defaults: the record is the one place the version is stated.
ARG ISAAC_SIM_VERSION
FROM nvcr.io/nvidia/isaac-sim:${ISAAC_SIM_VERSION}
ARG ISAAC_SIM_LINE

# Temporarily set to root for permission to install packages
USER 0:0

# Install packages
RUN apt update \
  && apt install -y \
    zip \
    nano \
    python3 \
    python3-venv \
    python3-pip \
  && apt -y autoremove \
  && apt clean autoclean \
  && rm -rf /var/lib/apt/lists/*

# Install the extension: the one zip in exts/ (put there by container/makefile) unpacks to
# /isaac-sim/exts/amt.dtp.ise-<version>/ (the folder carries the version, ADR-0044; Kit takes the version from the
# extension.toml inside it). It is enabled in the Extension Manager, as on a desktop install (docs: Deploy).
COPY exts/* /isaac-sim/exts/
RUN cd /isaac-sim/exts \
  && unzip *.zip \
  && rm *.zip \
  && chown -R 1234:1234 *


# from https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html

#ARG ROS_VERSION # from https://github.com/ros-infrastructure/ros-apt-source/releases/
#RUN apt update \
#  && apt install -y \
#    software-properties-common \
#    curl \
#  && add-apt-repository universe \
#  && apt update \
#  && curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_VERSION}/ros2-apt-source_${ROS_VERSION}.$(. /etc/os-release && echo ${UBUNTU_CODENAME:-${VERSION_CODENAME}})_all.deb" \
#  && dpkg -i /tmp/ros2-apt-source.deb \
#  && apt update \
#  && apt install -y \
#    ros-jazzy-ros-base \
#  && apt -y autoremove \
#  && apt clean autoclean \
#  && rm -rf /var/lib/apt/lists/*

#RUN echo "" >> /isaac-sim/.bashrc \
#  && echo "export isaac_sim_package_path=$HOME/isaacsim" >> /isaac-sim/.bashrc \
#  && echo "export ROS_DISTRO=jazzy" >> /isaac-sim/.bashrc \
#  && echo "export RMW_IMPLEMENTATION=rmw_fastrtps_cpp" >> /isaac-sim/.bashrc \
#  && echo "export LD_LIBRARY_PATH=$LD_LIBRARY_PATH:/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/lib" >> /isaac-sim/.bashrc \
#  && echo "source /opt/ros/jazzy/setup.bash" >> /isaac-sim/.bashrc \
#  && echo "" >> /isaac-sim/.bashrc

# Create volume directories and make the default user the owner
RUN \
     mkdir -p /isaac-sim/.cache \
  && mkdir -p /isaac-sim/.nv/ComputeCache \
  && mkdir -p /isaac-sim/.nvidia-omniverse/logs \
  && mkdir -p /isaac-sim/.nvidia-omniverse/config \
  && mkdir -p /isaac-sim/.local/share/ov/data \
  && mkdir -p /isaac-sim/.local/share/ov/pkg \
  && mkdir -p "/isaac-sim/.local/share/ov/data/Kit/Isaac-Sim Streaming/${ISAAC_SIM_LINE}/" \
  && mkdir -p /files \
  && chown -R 1234:1234 /isaac-sim/.cache \
  && chown -R 1234:1234 /isaac-sim/.nv \
  && chown -R 1234:1234 /isaac-sim/.nvidia-omniverse \
  && chown -R 1234:1234 /isaac-sim/.local \
  && chown -R 1234:1234 /files

# Revert back to default isaac-sim user
USER 1234:1234

# Copy Configuration into the version line's config folder, and fill in the asset root's version line (the file
# carries the placeholder @ISAAC_SIM_LINE@ so that no tracked file states an Isaac Sim version)
COPY --chown=1234:1234 ["user.config.json", "/isaac-sim/.local/share/ov/data/Kit/Isaac-Sim Streaming/${ISAAC_SIM_LINE}/"]
RUN sed -i "s|@ISAAC_SIM_LINE@|${ISAAC_SIM_LINE}|g" "/isaac-sim/.local/share/ov/data/Kit/Isaac-Sim Streaming/${ISAAC_SIM_LINE}/user.config.json"

ENV AMT_DTP_ISE_CONFIG_PATH=/files/config.json
#ENV ACCEPT_EULA=Y

