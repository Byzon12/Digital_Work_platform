export function currentLocation(): Promise<{latitude:number, longitude:number, accuracy:number}> {
  return new Promise((resolve, reject) => {
    const fail = () => reject(new Error('Allow precise location access on HTTPS or localhost and try again.'))
    if (!navigator.geolocation) return fail()
    navigator.geolocation.getCurrentPosition(
      ({coords}) => resolve({latitude:coords.latitude, longitude:coords.longitude, accuracy:coords.accuracy}),
      fail, {enableHighAccuracy:true, timeout:15000, maximumAge:0})
  })
}
