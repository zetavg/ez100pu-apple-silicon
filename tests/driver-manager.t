use strict;
use warnings;
use Test::More;
use File::Temp qw(tempdir);
use File::Path qw(make_path);
use FindBin;
require "$FindBin::Bin/../scripts/driver-manager.pl";
sub fixture {
    my $root = tempdir(CLEANUP => 1);
    make_path("$root/private/var/db", "$root/source/Contents/MacOS", "$root/source/Contents/_CodeSignature");
    write_file("$root/source/Contents/Info.plist", 'plist', 0644);
    write_file("$root/source/Contents/MacOS/libccid.dylib", 'driver', 0755);
    write_file("$root/source/Contents/_CodeSignature/CodeResources", 'signature', 0644);
    return ($root, "$root/usr/local/libexec/SmartCardServices/drivers", "$root/private/var/db/ez100pu-apple-silicon");
}
sub fails {
    my ($block, $pattern, $name) = @_;
    eval { $block->() };
    like($@, $pattern, $name);
}
{
    my ($root, $drivers, $state) = fixture();
    ok(manage('install', "$root/source", 0, 0, $root, 1), 'clean install');
    ok(-f "$drivers/ifd-ez.bundle/Contents/Info.plist", 'installed');
    ok(!-e "$state/lock", 'lock released');
    fails(sub { manage('install', "$root/source", 0, 0, $root, 1) }, qr/Already managed/, 'refuse overwrite managed install');
    ok(manage('uninstall', undef, 0, 0, $root, 1), 'uninstall');
    ok(!-e "$drivers/ifd-ez.bundle", 'removed only installed driver');
    ok(!-e $state, 'state removed');
}
{
    my ($root, $drivers, $state) = fixture();
    make_path("$drivers/ifd-ez.bundle", "$drivers/ezusb.bundle");
    write_file("$drivers/ifd-ez.bundle/original", 'previous driver', 0600);
    write_file("$drivers/ezusb.bundle/original", 'previous vendor', 0600);
    fails(sub { manage('install', "$root/source", 0, 0, $root, 1) }, qr/Existing driver/, 'existing driver protected by default');
    fails(sub { manage('install', "$root/source", 0, 1, $root, 1) }, qr/Vendor driver/, 'vendor protected by default');
    is(read_file("$drivers/ifd-ez.bundle/original"), 'previous driver', 'original survives preflight');
    ok(manage('install', "$root/source", 1, 1, $root, 1), 'explicit replacement backs up both');
    is(read_file("$state/backup-vendor/original"), 'previous vendor', 'vendor backup intact');
    ok(manage('uninstall', undef, 0, 0, $root, 1), 'restore both');
    is(read_file("$drivers/ifd-ez.bundle/original"), 'previous driver', 'previous driver restored');
    is(read_file("$drivers/ezusb.bundle/original"), 'previous vendor', 'vendor restored');
}
{
    my ($root, $drivers, $state) = fixture();
    manage('install', "$root/source", 0, 0, $root, 1);
    write_file("$drivers/ifd-ez.bundle/foreign", 'keep', 0600);
    fails(sub { manage('uninstall', undef, 0, 0, $root, 1) }, qr/Unexpected bundle/, 'uninstall refuses unexpected files');
    is(read_file("$drivers/ifd-ez.bundle/foreign"), 'keep', 'foreign data preserved');
    unlink "$drivers/ifd-ez.bundle/foreign";
    unlink "$drivers/ifd-ez.bundle/Contents/Info.plist";
    write_file("$drivers/ifd-ez.bundle/Contents/Info.plist", 'modified', 0644);
    fails(sub { manage('uninstall', undef, 0, 0, $root, 1) }, qr/changed/, 'uninstall refuses modified files');
}
{
    my ($root, $drivers, $state) = fixture();
    make_path("$drivers/ezusb.bundle");
    write_file("$drivers/ezusb.bundle/original", 'old vendor', 0644);
    manage('install', "$root/source", 1, 0, $root, 1);
    make_path("$drivers/ezusb.bundle");
    write_file("$drivers/ezusb.bundle/new", 'new vendor', 0644);
    fails(sub { manage('uninstall', undef, 0, 0, $root, 1) }, qr/restore collision/, 'vendor restoration collision fails before mutation');
    ok(-e "$drivers/ifd-ez.bundle", 'installed driver preserved on restore collision');
    is(read_file("$state/backup-vendor/original"), 'old vendor', 'backup preserved on collision');
}
for my $kind ('file symlink', 'directory symlink', 'hardlink', 'extra') {
    my ($root, $drivers, $state) = fixture();
    if ($kind eq 'file symlink') {
        unlink "$root/source/Contents/Info.plist";
        symlink '/etc/passwd', "$root/source/Contents/Info.plist";
    } elsif ($kind eq 'directory symlink') {
        rename "$root/source/Contents", "$root/other";
        symlink "$root/other", "$root/source/Contents";
    } elsif ($kind eq 'hardlink') {
        link "$root/source/Contents/Info.plist", "$root/hardlink";
    } else {
        write_file("$root/source/extra", 'extra', 0644);
    }
    fails(sub { manage('install', "$root/source", 0, 0, $root, 1) }, qr/symlink|Unsafe|Unexpected/, "reject $kind");
    ok(!-e "$drivers/ifd-ez.bundle", 'no driver installed');
}
{
    my ($root, $drivers, $state) = fixture();
    make_path("$root/usr/local/libexec/SmartCardServices");
    symlink "$root/source", $drivers;
    fails(sub { manage('install', "$root/source", 0, 0, $root, 1) }, qr/Unsafe directory/, 'reject symlink in destination ancestors');
    ok(-f "$root/source/Contents/Info.plist", 'symlink target untouched');
}
{
    my ($root, $drivers, $state) = fixture();
    make_path("$drivers/ifd-ez.bundle");
    write_file("$drivers/ifd-ez.bundle/legacy", 'unmanaged', 0644);
    manage('uninstall', undef, 0, 0, $root, 1);
    is(read_file("$drivers/ifd-ez.bundle/legacy"), 'unmanaged', 'uninstall never deletes untracked installation');
}
{
    my ($root, $drivers, $state) = fixture();
    manage('install', "$root/source", 0, 0, $root, 1);
    my $r = decode_json(read_file("$state/record.json"));
    $r->{phase} = 'installing';
    save_record($state, $r);
    fails(sub { manage('install', "$root/source", 0, 0, $root, 1) }, qr/Recovered interrupted/, 'recover interrupted commit');
    ok(!-e "$drivers/ifd-ez.bundle", 'interrupted install rolled back');
}
{
    my ($root, $drivers, $state) = fixture();
    make_path("$drivers/ezusb.bundle");
    write_file("$drivers/ezusb.bundle/previous", 'previous', 0644);
    manage('install', "$root/source", 1, 0, $root, 1);
    my $r = decode_json(read_file("$state/record.json"));
    $r->{phase} = 'uninstalling';
    save_record($state, $r);
    move_path("$drivers/ifd-ez.bundle", "$state/removed");
    fails(sub { manage('uninstall', undef, 0, 0, $root, 1) }, qr/Recovered interrupted/, 'recover interrupted uninstall');
    is(read_file("$drivers/ezusb.bundle/previous"), 'previous', 'recovery restores vendor');
}
done_testing();
