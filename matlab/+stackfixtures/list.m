function cases = list(options)
%list List the cases of the fixture repository.
%
%   cases = stackfixtures.list() returns the valid cases as a struct with
%   one field per case. The field name is made from the case id:
%   tiff/plain-uint16 becomes tiff_plain_uint16. The struct can be the
%   value of a TestParameter property.
%
%   cases = stackfixtures.list(Folder="invalid") returns the cases that
%   must give an error.
%
%   Each field holds a struct with these fields:
%
%       id        Case id, like 'tiff/plain-uint16'
%       folder    Folder of the files, relative to the repository
%       open      Name of the file to open
%       parts     Names of the files of the recording, in order
%       hints     What the file does not say: dataset, data_order
%       source    Where the expected values come from, or for an invalid
%                 case what was changed in the file
%
%   and for a valid case also:
%
%       order     Dimension letters in stack order, like 'YXCZT'
%       size      Length of each dimension of order
%       class     Class of the pixels
%       warning   True if opening the file must give a warning
%       metadata  pixel_size_um and frame_interval_s, if the file has them
%
%   See also stackfixtures.path, stackfixtures.expected

    arguments
        options.Folder (1,1) string {mustBeMember(options.Folder, ["valid", "invalid"])} = "valid"
    end

    repositoryFolder = fileparts(fileparts(fileparts(mfilename('fullpath'))));
    manifest = jsondecode(fileread(fullfile(repositoryFolder, 'manifest.json')));
    entries = manifest.cases;
    if isstruct(entries)
        entries = num2cell(entries); % jsondecode does this if all entries have the same fields
    end

    cases = struct();
    for i = 1:numel(entries)
        entry = entries{i};
        isInvalid = startsWith(entry.id, 'invalid/');
        if isInvalid == (options.Folder == "invalid")
            fieldName = regexprep(entry.id, '\W', '_');
            cases.(fieldName) = convertEntry(entry, isInvalid);
        end
    end
end

function item = convertEntry(entry, isInvalid)
    item = struct();
    item.id = entry.id;
    item.folder = entry.folder;
    item.open = entry.open;
    item.parts = reshape(getOptionalField(entry, 'parts', {entry.open}), 1, []);
    item.hints = getOptionalField(entry, 'hints', struct());
    if isInvalid
        item.source = entry.change;
        return
    end

    item.source = entry.source;
    item.order = entry.expect.order;
    item.size = reshape(entry.expect.size, 1, []); % jsondecode returns a column
    item.class = entry.expect.class;
    item.warning = getOptionalField(entry.expect, 'warning', false);
    item.metadata = getOptionalField(entry, 'metadata', struct());
    if isfield(item.metadata, 'pixel_size_um')
        item.metadata.pixel_size_um = reshape(item.metadata.pixel_size_um, 1, []);
    end
end

function value = getOptionalField(S, name, defaultValue)
    if isfield(S, name)
        value = S.(name);
    else
        value = defaultValue;
    end
end
