# WRF 4.5.2 + WPS 4.5 (gfortran, MPICH) + Python p/ gerar os mapas.
# A compilação leva ~40-90 min na 1ª vez; o GitHub Actions guarda as camadas em cache.
FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential gfortran m4 csh tcsh perl curl ca-certificates file git time \
    libnetcdf-dev libnetcdff-dev netcdf-bin mpich libmpich-dev libpng-dev zlib1g-dev libjasper-dev libtirpc-dev \
    gettext-base python3 python3-numpy python3-netcdf4 python3-matplotlib python3-pil python3-scipy python3-cartopy \
    && rm -rf /var/lib/apt/lists/*

# NetCDF "em um prefixo só" (o configure do WRF espera $NETCDF/include e $NETCDF/lib)
RUN mkdir -p /opt/netcdf && ln -s /usr/include /opt/netcdf/include && ln -s /usr/lib/$(gcc -dumpmachine) /opt/netcdf/lib
ENV NETCDF=/opt/netcdf WRF_EM_CORE=1 NETCDF_classic=1

# ---- WRF ----
RUN mkdir -p /opt/WRF && curl -fsSL https://github.com/wrf-model/WRF/releases/download/v4.5.2/v4.5.2.tar.gz | tar xz -C /opt/WRF --strip-components=1
WORKDIR /opt/WRF
RUN OPT=$(printf '1\n1\n' | ./configure 2>&1 | grep -E '^ *[0-9]+\. +\(dmpar\) +GNU \(gfortran/gcc\)' | head -1 | sed -E 's/^ *([0-9]+)\..*/\1/') \
 && echo "WRF configure: opção $OPT (dmpar gfortran)" && printf "${OPT}\n1\n" | ./configure > configure.log 2>&1 \
 && (J="-j 4" ./compile em_real > compile.log 2>&1 || true) && tail -25 compile.log \
 && test -x main/wrf.exe && test -x main/real.exe

# ---- WPS ----
RUN mkdir -p /opt/WPS && curl -fsSL https://github.com/wrf-model/WPS/archive/refs/tags/v4.5.tar.gz | tar xz -C /opt/WPS --strip-components=1
WORKDIR /opt/WPS
RUN export JASPERLIB=/usr/lib/$(gcc -dumpmachine) JASPERINC=/usr/include \
 && OPT=$(printf '1\n' | ./configure 2>&1 | grep -E '^ *[0-9]+\. +Linux .*gfortran +\(serial\) *$' | head -1 | sed -E 's/^ *([0-9]+)\..*/\1/') \
 && echo "WPS configure: opção $OPT (serial gfortran)" && printf "${OPT}\n" | ./configure > configure.log 2>&1 \
 && (./compile > compile.log 2>&1 || true) && tail -15 compile.log \
 && test -x geogrid.exe && test -x ungrib.exe && test -x metgrid.exe

WORKDIR /repo
