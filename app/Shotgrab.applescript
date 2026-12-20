-- Shotgrab as a normal Mac app: starts the local server in the background, opens the browser,
-- and stops the server when you Quit from the Dock.
property envPath : "export PATH=/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin:/usr/bin:/bin:$PATH; "
property appURL : "http://127.0.0.1:8765/"
property serverPID : ""

on isUp()
	try
		do shell script "curl -sf " & appURL & "api/health >/dev/null"
		return true
	on error
		return false
	end try
end isUp

on run
	set serverPID to ""
	if isUp() then
		open location appURL
		return
	end if

	set need to do shell script envPath & "for t in ffmpeg yt-dlp; do command -v $t >/dev/null || printf '%s ' $t; done; true"
	if need is not "" then
		set hasBrew to (do shell script envPath & "command -v brew >/dev/null && echo yes || echo no")
		if hasBrew is "no" then
			display dialog "Shotgrab needs Homebrew (one time). brew.sh will open: paste the install line it shows into Terminal, then open Shotgrab again." buttons {"OK"} default button 1 with icon caution
			open location "https://brew.sh"
			quit
			return
		end if
		display dialog "First run: Shotgrab needs to install " & need & "(a few minutes, one time only)." buttons {"Cancel", "Install"} default button 2
		try
			with timeout of 1800 seconds
				do shell script envPath & "brew install " & need
			end timeout
		on error e
			display dialog "Install failed:" & return & e buttons {"OK"} default button 1 with icon stop
			quit
			return
		end try
	end if

	-- YouTube and Instagram change often: refresh yt-dlp at most once a week, in the background.
	do shell script envPath & "S=$HOME/Library/Caches/Shotgrab/.ytdlp-updated; mkdir -p \"$(dirname \"$S\")\"; " & ¬
		"if [ ! -f \"$S\" ] || [ -n \"$(find \"$S\" -mtime +6)\" ]; then (brew upgrade yt-dlp; touch \"$S\") >/dev/null 2>&1 & fi"

	set res to quoted form of (POSIX path of (path to me) & "Contents/Resources")
	set serverPID to do shell script envPath & "cd " & res & "; nohup python3 server.py --no-browser > \"$HOME/Library/Logs/Shotgrab.log\" 2>&1 < /dev/null & echo $!"

	repeat 40 times
		if isUp() then exit repeat
		delay 0.25
	end repeat
	if isUp() then
		open location appURL
	else
		display dialog "Shotgrab could not start. Details are in ~/Library/Logs/Shotgrab.log" buttons {"OK"} default button 1 with icon stop
		quit
	end if
end run

-- Clicking the Dock icon again reopens the page.
on reopen
	open location appURL
end reopen

on quit
	if serverPID is not "" then
		try
			do shell script "kill " & serverPID
		end try
	end if
	continue quit
end quit
