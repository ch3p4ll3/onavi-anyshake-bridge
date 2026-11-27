<?xml version='1.0' encoding='utf-8'?>
<FDSNStationXML xmlns="http://www.fdsn.org/xml/station/1" schemaVersion="1.2">
  <Source>onavi-anyshake-bridge</Source>
  <Module>gen_stationxml.py</Module>
  <Created>{{.StartTime}}</Created>
  <Network code="{{.NetworkCode}}">
    <Station code="{{.StationCode}}">
      <Description>{{.StationDescription}}</Description>
      <Latitude>{{.Latitude}}</Latitude>
      <Longitude>{{.Longitude}}</Longitude>
      <Elevation>{{.Elevation}}</Elevation>
      <Site>
        <Name>{{.StationDescription}}</Name>
      </Site>
      <Channel code="{{.ChannelCode1}}" locationCode="{{.LocationCode}}">
        <Latitude>{{.Latitude}}</Latitude>
        <Longitude>{{.Longitude}}</Longitude>
        <Elevation>{{.Elevation}}</Elevation>
        <Depth>0</Depth>
        <Azimuth>0</Azimuth>
        <Dip>-90</Dip>
        <SampleRate>{{.SampleRate}}</SampleRate>
        <Sensor>
          <Description>ONAVI-B 3-axis accelerometer</Description>
        </Sensor>
        <Response>
          <InstrumentSensitivity>
            <Value>1670.70304334</Value>
            <Frequency>0.0</Frequency>
            <InputUnits>
              <Name>m/s**2</Name>
            </InputUnits>
            <OutputUnits>
              <Name>count</Name>
            </OutputUnits>
          </InstrumentSensitivity>
          <Stage number="1">
            <PolesZeros>
              <Description>ONAVI-B flat acceleration response with 2-pole 50 Hz anti-alias low-pass</Description>
              <InputUnits>
                <Name>m/s**2</Name>
              </InputUnits>
              <OutputUnits>
                <Name>count</Name>
              </OutputUnits>
              <PzTransferFunctionType>LAPLACE (RADIANS/SECOND)</PzTransferFunctionType>
              <NormalizationFactor>98696.0440109</NormalizationFactor>
              <NormalizationFrequency>0.0</NormalizationFrequency>
              <Pole number="1">
                <Real>-222.144146908</Real>
                <Imaginary>222.144146908</Imaginary>
              </Pole>
              <Pole number="2">
                <Real>-222.144146908</Real>
                <Imaginary>-222.144146908</Imaginary>
              </Pole>
            </PolesZeros>
            <StageGain>
              <Value>1670.70304334</Value>
              <Frequency>0.0</Frequency>
            </StageGain>
          </Stage>
        </Response>
      </Channel>
      <Channel code="{{.ChannelCode2}}" locationCode="{{.LocationCode}}">
        <Latitude>{{.Latitude}}</Latitude>
        <Longitude>{{.Longitude}}</Longitude>
        <Elevation>{{.Elevation}}</Elevation>
        <Depth>0</Depth>
        <Azimuth>90</Azimuth>
        <Dip>0</Dip>
        <SampleRate>{{.SampleRate}}</SampleRate>
        <Sensor>
          <Description>ONAVI-B 3-axis accelerometer</Description>
        </Sensor>
        <Response>
          <InstrumentSensitivity>
            <Value>1670.70304334</Value>
            <Frequency>0.0</Frequency>
            <InputUnits>
              <Name>m/s**2</Name>
            </InputUnits>
            <OutputUnits>
              <Name>count</Name>
            </OutputUnits>
          </InstrumentSensitivity>
          <Stage number="1">
            <PolesZeros>
              <Description>ONAVI-B flat acceleration response with 2-pole 50 Hz anti-alias low-pass</Description>
              <InputUnits>
                <Name>m/s**2</Name>
              </InputUnits>
              <OutputUnits>
                <Name>count</Name>
              </OutputUnits>
              <PzTransferFunctionType>LAPLACE (RADIANS/SECOND)</PzTransferFunctionType>
              <NormalizationFactor>98696.0440109</NormalizationFactor>
              <NormalizationFrequency>0.0</NormalizationFrequency>
              <Pole number="1">
                <Real>-222.144146908</Real>
                <Imaginary>222.144146908</Imaginary>
              </Pole>
              <Pole number="2">
                <Real>-222.144146908</Real>
                <Imaginary>-222.144146908</Imaginary>
              </Pole>
            </PolesZeros>
            <StageGain>
              <Value>1670.70304334</Value>
              <Frequency>0.0</Frequency>
            </StageGain>
          </Stage>
        </Response>
      </Channel>
      <Channel code="{{.ChannelCode3}}" locationCode="{{.LocationCode}}">
        <Latitude>{{.Latitude}}</Latitude>
        <Longitude>{{.Longitude}}</Longitude>
        <Elevation>{{.Elevation}}</Elevation>
        <Depth>0</Depth>
        <Azimuth>0</Azimuth>
        <Dip>0</Dip>
        <SampleRate>{{.SampleRate}}</SampleRate>
        <Sensor>
          <Description>ONAVI-B 3-axis accelerometer</Description>
        </Sensor>
        <Response>
          <InstrumentSensitivity>
            <Value>1670.70304334</Value>
            <Frequency>0.0</Frequency>
            <InputUnits>
              <Name>m/s**2</Name>
            </InputUnits>
            <OutputUnits>
              <Name>count</Name>
            </OutputUnits>
          </InstrumentSensitivity>
          <Stage number="1">
            <PolesZeros>
              <Description>ONAVI-B flat acceleration response with 2-pole 50 Hz anti-alias low-pass</Description>
              <InputUnits>
                <Name>m/s**2</Name>
              </InputUnits>
              <OutputUnits>
                <Name>count</Name>
              </OutputUnits>
              <PzTransferFunctionType>LAPLACE (RADIANS/SECOND)</PzTransferFunctionType>
              <NormalizationFactor>98696.0440109</NormalizationFactor>
              <NormalizationFrequency>0.0</NormalizationFrequency>
              <Pole number="1">
                <Real>-222.144146908</Real>
                <Imaginary>222.144146908</Imaginary>
              </Pole>
              <Pole number="2">
                <Real>-222.144146908</Real>
                <Imaginary>-222.144146908</Imaginary>
              </Pole>
            </PolesZeros>
            <StageGain>
              <Value>1670.70304334</Value>
              <Frequency>0.0</Frequency>
            </StageGain>
          </Stage>
        </Response>
      </Channel>
    </Station>
  </Network>
</FDSNStationXML>
