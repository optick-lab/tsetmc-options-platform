package jalali

import "fmt"

func ToGregorian(jy, jm, jd int) string {
	jy += 1595
	days := -355668 + (365 * jy) + ((jy / 33) * 8) + (((jy % 33) + 3) / 4) + jd
	if jm < 7 {
		days += (jm - 1) * 31
	} else {
		days += ((jm - 7) * 30) + 186
	}
	gy := 400 * (days / 146097)
	days %= 146097
	if days > 36524 {
		days--
		gy += 100 * (days / 36524)
		days %= 36524
		if days >= 365 {
			days++
		}
	}
	gy += 4 * (days / 1461)
	days %= 1461
	if days > 365 {
		gy += (days - 1) / 365
		days = (days - 1) % 365
	}
	gd := days + 1
	leap := 28
	if (gy%4 == 0 && gy%100 != 0) || gy%400 == 0 {
		leap = 29
	}
	salA := []int{0, 31, leap, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}
	gm := 0
	for gm < 13 && gd > salA[gm] {
		gd -= salA[gm]
		gm++
	}
	return fmt.Sprintf("%04d-%02d-%02d", gy, gm, gd)
}
